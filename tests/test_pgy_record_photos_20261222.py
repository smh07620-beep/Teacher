"""2026-12-22: 評核附相片——大小、權限、重新編碼、匯出、失敗時不留檔。"""
import base64
import io
import unittest
import zipfile
from unittest import mock

import docx
from PIL import Image

import test_pgy_course_steps_20261209 as base


def photo(size=(2400, 1200)):
    exif = Image.Exif()
    exif[0x010E] = "GPS-SECRET"
    out = io.BytesIO()
    Image.new("RGB", size, "teal").save(out, "JPEG", exif=exif)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


class RecordPhotoTests(base.PgyCourseStepTests):
    def test_full_flow(self):
        from teacher_app.courses import repository as courses
        from teacher_app.pgy import record_photos

        courses.set_pgy_steps("pgy-1", ["dops"])
        stu, tea = self.client_as("stu1"), self.client_as("tea1")
        url = "/api/pgy/course-records/evaluate"
        body = {"courseId": "pgy-1", "learner": "stu1", "kind": "dops", "ratings": [{"rating": 5}] * 6}
        self.assertEqual(tea.post(url, json={**body, "photos": [photo((10, 10))] * 4}).status_code, 400)
        self.assertEqual(tea.post(url, json={**body, "photos": ["data:image/svg+xml;base64,PHN2Zz4="]}).status_code, 400)
        # 寫入失敗：已上傳的相片要刪掉，評核也不算送出。
        with mock.patch.object(record_photos, "insert", side_effect=RuntimeError), mock.patch.object(record_photos, "discard") as discard:
            self.app.config["PROPAGATE_EXCEPTIONS"] = False
            self.assertEqual(tea.post(url, json={**body, "photos": [photo((10, 10))]}).status_code, 500)
            self.assertEqual(len(discard.call_args.args[1]), 1)
        self.assertTrue(self.steps()["dops"]["waiting"])

        result = tea.post(url, json={**body, "photos": [photo(), photo((20, 20))]})
        self.assertEqual(result.status_code, 200, result.get_json())
        links = self.steps()["dops"]["photos"]
        self.assertEqual(len(links), 2)
        served = stu.get(links[0])
        image = Image.open(io.BytesIO(served.data))
        self.assertEqual((image.format, image.size), ("JPEG", (1600, 800)))
        self.assertNotIn(b"GPS-SECRET", served.data)
        self.assertEqual(tea.get(links[0]).status_code, 200)
        self.assertEqual(self.client_as("tea2").get(links[0]).status_code, 403)
        self.assertEqual(self.app.test_client().get(links[0]).status_code, 401)
        context = tea.get("/api/pgy/course-records/context?courseId=pgy-1&learner=stu1").get_json()
        self.assertEqual(context["history"][0]["photos"], links)
        archive = zipfile.ZipFile(io.BytesIO(tea.get("/api/progress/learner-export.zip?username=stu1").data))
        self.assertEqual(len([n for n in archive.namelist() if n.endswith(".jpg")]), 2)
        word = next(n for n in archive.namelist() if "DOPS" in n and n.endswith(".docx"))
        self.assertEqual(len(docx.Document(io.BytesIO(archive.read(word))).inline_shapes), 2)

    def test_template_photo_field(self):
        from teacher_app.pgy.course_record_export import fill_docx

        template = docx.Document()
        template.add_paragraph("相片：{photos}")
        raw = io.BytesIO()
        template.save(raw)
        content = base64.b64decode(photo((30, 30)).split(",")[1])
        filled = docx.Document(io.BytesIO(fill_docx(raw.getvalue(), {}, None, [content, content])))
        self.assertEqual((filled.paragraphs[0].text, len(filled.inline_shapes)), ("相片：", 2))
        self.assertEqual(docx.Document(io.BytesIO(fill_docx(raw.getvalue(), {}, None))).paragraphs[0].text, "相片：")


if __name__ == "__main__":
    unittest.main()
