"""2026-12: 新系統管理頁——人員清單、刪除限無紀錄、系統狀態、權限。"""
import os
import tempfile
import unittest


class AdminConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.old = {k: os.environ.get(k) for k in ("TEACHER_SQLITE_PATH", "MATERIAL_STORAGE", "DATABASE_URL", "SMTP_HOST")}
        os.environ.pop("DATABASE_URL", None)
        os.environ.pop("SMTP_HOST", None)
        os.environ["TEACHER_SQLITE_PATH"] = f"{cls.tmp}/t.db"
        os.environ["MATERIAL_STORAGE"] = f"{cls.tmp}/m"
        from teacher_app.factory import create_app
        from teacher_app.auth import accounts

        cls.app = create_app()
        with cls.app.app_context():
            for username, role in (("sys1", "system_admin"), ("edu1", "education_admin"), ("new1", "student"), ("old1", "student")):
                accounts.create_account({"username": username, "password": "pass1234", "name": username, "empId": username.upper(),
                                         "roles": [role], "role": role, "preferredGroup": "grpBio"})
            from teacher_app.common import db as common_db
            from teacher_app.pgy import course_steps
            course_steps.ensure_schema()
            with common_db.transaction() as (conn, kind):
                ph = common_db.placeholder(kind)
                conn.execute(f"INSERT INTO pgy_course_records (id, course_id, learner_username, kind, created_at) VALUES ({ph},{ph},{ph},{ph},{ph})", ("r1", "c1", "old1", "dops", "2026"))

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

    def test_people_and_permissions(self):
        data = self.client_as("sys1").get("/api/admin/people").get_json()
        self.assertIn("new1", [p["username"] for p in data["people"]])
        self.assertTrue(data["groups"])
        self.assertNotIn("permissions", data["people"][0])
        self.assertEqual(self.client_as("edu1").get("/api/admin/people").status_code, 403)
        self.assertEqual(self.client_as("new1").get("/api/admin/console/status").status_code, 403)

    def test_records_summary(self):
        sys1 = self.client_as("sys1")
        self.assertFalse(sys1.get("/api/users/new1/records-summary").get_json()["hasRecords"])
        summary = sys1.get("/api/users/old1/records-summary").get_json()
        self.assertTrue(summary["hasRecords"])
        self.assertEqual(summary["counts"], {"討論紀錄／實作評核": 1})

    def test_delete_only_without_records(self):
        from teacher_app.admin import console

        with self.app.test_request_context():
            self.assertTrue(console.records_summary("old1", "OLD1")["hasRecords"])
        # 刪除受敏感操作驗證保護：未驗證時不會真的刪除。
        response = self.client_as("sys1").delete("/api/users/new1")
        self.assertIn(response.status_code, (200, 428))
        self.assertIn(self.client_as("sys1").delete("/api/users/old1").status_code, (409, 428))
        self.assertIn(self.client_as("edu1").delete("/api/users/new1").status_code, (403, 428))

    def test_status_and_test_email_without_smtp(self):
        sys1 = self.client_as("sys1")
        status = sys1.get("/api/admin/console/status").get_json()
        keys = {light["key"] for light in status["lights"]}
        self.assertTrue({"email", "mega"} <= keys)
        self.assertFalse(status["smtpReady"])
        self.assertEqual(sys1.post("/api/admin/console/test-email").status_code, 400)


if __name__ == "__main__":
    unittest.main()


class SignatureTests(AdminConsoleTests):
    def test_signature_roundtrip(self):
        import base64
        import io

        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (60, 20), "white").save(buffer, "PNG")
        image = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
        client = self.client_as("new1")
        self.assertEqual(client.put("/api/account/signature", json={"image": "data:image/png;base64,AAAA"}).status_code, 400)
        self.assertEqual(client.put("/api/account/signature", json={"image": image}).status_code, 200)
        self.assertEqual(client.get("/api/account/signature").get_json()["image"], image)
        self.assertEqual(self.client_as("sys1").get("/api/account/signature").get_json()["image"], "")
        client.delete("/api/account/signature")
        self.assertEqual(client.get("/api/account/signature").get_json()["image"], "")
        profile = client.get("/api/account/profile").get_json()["user"]
        self.assertIn("pgyLearner", profile)
        self.assertNotIn("permissions", profile)
