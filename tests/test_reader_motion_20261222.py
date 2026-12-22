"""2026-12-22: 教材動畫的版面分析、快取、權限與 AI 語音字幕。"""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from teacher_app.materials import reader_motion

NOW = "2026-12-22 10:00"


def png(image):
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def bullets(count=4):
    image = Image.new("RGB", (1280, 720), "#ffffff")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1280, 110), fill="#2f6b4f")
    for index in range(count):
        for word in range(8):  # 字和字之間有空隙，仍要算同一行
            draw.rectangle((90 + word * 44, 170 + index * 80, 124 + word * 44, 205 + index * 80), fill="#222233")
    draw.rectangle((1180, 690, 1230, 705), fill="#888888")  # 頁碼
    return image


class AnalysePageTests(unittest.TestCase):
    def test_bullets_reveal_line_by_line_without_title_or_page_number(self):
        items = reader_motion.analyse_page(png(bullets()))
        self.assertEqual([i["k"] for i in items], ["text"] * 4)
        self.assertEqual(sorted(items, key=lambda i: i["y"]), items)
        self.assertEqual({i["c"] for i in items}, {"#ffffff"})
        # 遮片要完整蓋住文字（座標誤差不能露出邊緣）。
        first = items[0]
        self.assertLessEqual(first["x"] * 1280, 90)
        self.assertGreaterEqual((first["x"] + first["w"]) * 1280, 432)

    def test_flow_boxes_light_up_one_by_one(self):
        image = Image.new("RGB", (1280, 720), "#f4f7f5")
        draw = ImageDraw.Draw(image)
        draw.rectangle((50, 40, 400, 90), fill="#114433")
        for index in range(4):
            x = 60 + index * 300
            draw.rectangle((x, 280, x + 220, 430), fill="#ffffff", outline="#2f6b4f", width=4)
            if index < 3:
                draw.polygon([(x + 235, 340), (x + 235, 370), (x + 262, 355)], fill="#cc5555")
        items = reader_motion.analyse_page(png(image))
        self.assertEqual(len(items), 4)
        self.assertEqual(sorted(items, key=lambda i: i["x"]), items)

    def test_uncertain_pages_stay_static(self):
        gradient = Image.linear_gradient("L").resize((1280, 720)).convert("RGB")
        self.assertEqual(reader_motion.analyse_page(png(gradient)), [])
        self.assertEqual(reader_motion.analyse_page(png(Image.new("RGB", (1280, 720), "white"))), [])
        table = bullets(0)
        draw = ImageDraw.Draw(table)
        for row in range(12):
            for column in range(6):
                draw.rectangle((80 + column * 190, 140 + row * 45, 150 + column * 190, 160 + row * 45), fill="#222222")
        self.assertEqual(reader_motion.analyse_page(png(table)), [])


class CaptionTests(unittest.TestCase):
    def test_cues_stay_inside_their_own_page(self):
        plan = ["先核對病人身分。再選擇採血管，注意順序。", "", "最後上機"]
        segments = [{"page": 0, "startMs": 0, "endMs": 4000}, {"page": 1, "startMs": 4400, "endMs": 4400}, {"page": 2, "startMs": 4800, "endMs": 6000}]
        cues = reader_motion.caption_cues(plan, segments)
        self.assertEqual([c["text"] for c in cues], ["先核對病人身分。", "再選擇採血管，注意順序。", "最後上機"])
        self.assertEqual((cues[0]["start"], cues[1]["end"], cues[2]["start"], cues[2]["end"]), (0, 4.0, 4.8, 6.0))
        self.assertTrue(all(len(c["text"]) <= 26 for c in reader_motion.caption_cues(["長" * 100], segments[:1])))


class MotionApiTests(unittest.TestCase):
    def setUp(self):
        self.old = {k: os.environ.get(k) for k in ("TEACHER_SQLITE_PATH", "MATERIAL_STORAGE", "DATABASE_URL")}
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in self.old.items()])
        folder = tempfile.mkdtemp()
        os.environ.pop("DATABASE_URL", None)
        os.environ.update(TEACHER_SQLITE_PATH=f"{folder}/t.db", MATERIAL_STORAGE=f"{folder}/m")
        from teacher_app.auth import accounts
        from teacher_app.factory import create_app
        from teacher_app.materials import repository

        self.app = create_app()
        with self.app.app_context():
            for name, group in (("stu1", "grpBio"), ("stu2", "grpHema")):
                accounts.create_account({"username": name, "password": "pass1234", "name": name, "empId": name, "roles": ["student"],
                                         "role": "student", "preferredArea": "internal", "preferredGroup": group})
            repository.insert_material({
                "id": "deck", "filename": "a.pptx", "title": "投影片", "description": "", "category": "", "group_key": "grpBio",
                "training_area": "internal", "course_id": "", "folder": "deck", "page_count": 2, "date_added": NOW, "storage_filename": "a.pptx",
                "storage_backend": "local", "storage_key": "", "slides_prefix": "", "storage_meta": json.dumps({"slideFormat": "png"}),
                "material_type": "standard", "atlas_meta": "{}", "active": True, "audience_scope": "group_only"})
        # 儲存路徑在行程內只算一次，這裡明確指定到本測試的資料夾。
        self.app.config["STORAGE_PATHS"] = self.app.config["STORAGE_PATHS"].with_runtime_overrides(uploaded_slides_dir=f"{folder}/slides")
        slides = Path(folder) / "slides" / "deck"
        slides.mkdir(parents=True)
        (slides / "slide-01.png").write_bytes(png(bullets()))  # 第 2 頁缺檔：不能讓整份失敗

    def client(self, username):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session.update(username=username, session_version=1)
        return client

    def test_first_request_schedules_then_serves_cached_layout(self):
        url = "/api/materials/deck/motion"
        self.assertEqual(self.app.test_client().get(url).status_code, 401)
        self.assertEqual(self.client("stu2").get(url).status_code, 404)
        first = self.client("stu1").get(url)
        self.assertEqual((first.status_code, first.get_json()["ready"]), (202, False))
        reader_motion._pool.submit(lambda: None).result(timeout=30)
        data = self.client("stu1").get(url).get_json()
        self.assertTrue(data["ready"])
        self.assertEqual([len(page) for page in data["pages"]], [4, 0])
        from teacher_app.materials import repository

        entry = repository.get_material("deck")
        self.assertIsNone(reader_motion.load({**entry, "currentVersion": 9}))  # 換版要重算
        self.assertEqual(self.client("stu1").get("/api/materials/deck/narration-captions").get_json(), {"cues": []})


if __name__ == "__main__":
    unittest.main()
