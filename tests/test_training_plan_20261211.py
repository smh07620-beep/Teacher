"""2026-12: 訓練計畫年度版本——解析檢驗科計畫表、差異、啟用、權限。"""
import os
import tempfile
import unittest
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "training_plan_2026.docx"


class TrainingPlanParseTests(unittest.TestCase):
    def test_parses_stages_items_and_steps(self):
        from teacher_app.pgy.training_plan import parse_plan

        plan = parse_plan(FIXTURE.read_bytes())
        stages = {s["stage"]: s for s in plan["stages"]}
        bio = stages["基礎臨床生化學訓練"]
        self.assertEqual(bio["duration"], "5個月")
        self.assertEqual(bio["assessments"], ["DOPS", "筆試"])
        first = bio["items"][0]
        self.assertTrue(first["name"].startswith("1.生化檢驗作業流程"))
        self.assertEqual(first["steps"], ["discussion"])
        self.assertIn("dops", bio["items"][2]["steps"])
        self.assertGreaterEqual(len(plan["stages"]), 8)

    def test_rejects_non_docx(self):
        from teacher_app.pgy.training_plan import PlanError, parse_plan

        with self.assertRaises(PlanError):
            parse_plan(b"not a docx")

    def test_diff(self):
        from teacher_app.pgy.training_plan import diff

        old = {"stages": [{"items": [{"key": "A::x", "steps": []}, {"key": "A::y", "steps": []}]}]}
        new = {"stages": [{"items": [{"key": "A::x", "steps": ["dops"]}, {"key": "A::z", "steps": []}]}]}
        result = diff(old, new)
        self.assertEqual(result["added"], ["A::z"])
        self.assertEqual(result["removed"], ["A::y"])
        self.assertEqual(result["changed"][0]["fields"], ["steps"])


class TrainingPlanApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.old = {k: os.environ.get(k) for k in ("TEACHER_SQLITE_PATH", "MATERIAL_STORAGE", "DATABASE_URL")}
        os.environ.pop("DATABASE_URL", None)
        os.environ["TEACHER_SQLITE_PATH"] = f"{cls.tmp}/t.db"
        os.environ["MATERIAL_STORAGE"] = f"{cls.tmp}/m"
        from teacher_app.factory import create_app
        from teacher_app.auth import accounts

        cls.app = create_app()
        with cls.app.app_context():
            for username, role in (("adm1", "education_admin"), ("tea1", "clinical_teacher"), ("stu1", "student")):
                accounts.create_account({"username": username, "password": "pass1234", "name": username, "empId": username.upper(),
                                         "roles": [role], "role": role, "preferredGroup": "grpBio"})

    @classmethod
    def tearDownClass(cls):
        for key, value in cls.old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def client_as(self, username):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["username"] = username
            session["session_version"] = 1
        client.environ_base["HTTP_ORIGIN"] = "http://localhost"
        return client

    def upload(self, client, year):
        with FIXTURE.open("rb") as handle:
            return client.post("/api/training-plans", data={"year": year, "file": (handle, "plan.docx")}, content_type="multipart/form-data")

    def test_upload_edit_activate(self):
        adm = self.client_as("adm1")
        self.assertEqual(self.upload(self.client_as("tea1"), "2026").status_code, 403)
        self.assertEqual(self.client_as("stu1").get("/api/training-plans").status_code, 403)
        first = self.upload(adm, "2026").get_json()
        self.assertEqual(first["status"], "draft")
        self.assertFalse(first["diff"]["hasBase"])
        self.assertEqual(adm.post(f"/api/training-plans/{first['id']}/activate").get_json()["status"], "active")
        second = self.upload(adm, "2027").get_json()
        self.assertEqual(second["diff"]["added"], [])
        content = second["content"]
        content["stages"][0]["items"].append({"name": "新要項", "steps": ["dops"]})
        saved = adm.put(f"/api/training-plans/{second['id']}", json={"content": content}).get_json()
        self.assertIn(f"{content['stages'][0]['stage']}::新要項", saved["diff"]["added"])
        adm.post(f"/api/training-plans/{second['id']}/activate")
        statuses = {p["year"]: p["status"] for p in adm.get("/api/training-plans").get_json()["plans"]}
        self.assertEqual(statuses, {"2027": "active", "2026": "archived"})
        self.assertEqual(adm.put(f"/api/training-plans/{first['id']}", json={"content": content}).status_code, 409)
        items = self.client_as("tea1").get("/api/training-plans/active/items").get_json()
        self.assertEqual(items["plan"]["year"], "2027")
        self.assertEqual(self.client_as("stu1").get("/api/training-plans/active/items").status_code, 403)


if __name__ == "__main__":
    unittest.main()
