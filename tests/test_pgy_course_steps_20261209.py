"""2026-12: PGY 課程頁的討論紀錄 → 實作評核 → 學員確認 → 安排重評。"""
import datetime
import os
import tempfile
import unittest


class PgyCourseStepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.old = {k: os.environ.get(k) for k in ("TEACHER_SQLITE_PATH", "MATERIAL_STORAGE", "DATABASE_URL")}
        os.environ.pop("DATABASE_URL", None)
        os.environ["TEACHER_SQLITE_PATH"] = f"{cls.tmp}/t.db"
        os.environ["MATERIAL_STORAGE"] = f"{cls.tmp}/m"
        from teacher_app.factory import create_app
        from teacher_app.auth import accounts
        from teacher_app.courses import repository as courses
        from teacher_app.learning import assignment_service

        cls.app = create_app()
        with cls.app.app_context():
            for username, roles, group in (("adm1", ["education_admin"], "grpBio"), ("stu1", ["student"], "grpBio"),
                                           ("tea1", ["clinical_teacher"], "grpBio"), ("tea2", ["clinical_teacher"], "grpHema")):
                accounts.create_account({"username": username, "password": "pass1234", "name": username, "empId": username.upper(),
                                         "roles": roles, "role": roles[0], "preferredArea": "pgy", "preferredGroup": group})
            now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            courses.create_course(course_id="pgy-1", area="pgy", group="grpBio", title="PGY 生化", description="", date_added=now, active=True, lifecycle_status="published")
            courses.set_pgy_steps("pgy-1", ["discussion", "dops"])
            from teacher_app.auth import service as auth_service
            from teacher_app.auth import repository as auth_repository
            admin = auth_service.public_user(auth_repository.find_user("adm1"), include_roles=True)
            assignment_service.create_assignment(admin, {"courseId": "pgy-1", "assigneeType": "user", "assigneeKey": "stu1", "requirement": "required"})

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

    def steps(self):
        return {s["kind"]: s for s in self.client_as("stu1").get("/api/learn/course/pgy-1?view=learner").get_json()["steps"]}

    def test_full_flow(self):
        stu, tea = self.client_as("stu1"), self.client_as("tea1")
        self.assertEqual(self.steps()["discussion"]["action"], "write")
        self.assertTrue(self.steps()["dops"]["waiting"])
        self.assertEqual(stu.post("/api/pgy/course/pgy-1/discussion", json={"text": "短"}).status_code, 400)
        self.assertEqual(stu.post("/api/pgy/course/pgy-1/discussion", json={"text": "今天討論了品管規則與異常處理流程"}).status_code, 200)
        # 學員不能評核；別組老師與教學管理者也不能。
        body = {"courseId": "pgy-1", "learner": "stu1", "kind": "discussion", "score": 90, "feedback": "很好"}
        self.assertEqual(stu.post("/api/pgy/course-records/evaluate", json=body).status_code, 403)
        self.assertEqual(self.client_as("tea2").post("/api/pgy/course-records/evaluate", json=body).status_code, 403)
        self.assertEqual(self.client_as("adm1").post("/api/pgy/course-records/evaluate", json=body).status_code, 403)
        pending = tea.get("/api/pgy/course-records/pending").get_json()["items"]
        self.assertIn(("stu1", "discussion"), {(i["learner"], i["kind"]) for i in pending})
        self.assertEqual(tea.post("/api/pgy/course-records/evaluate", json=body).status_code, 200)
        discussion = self.steps()["discussion"]
        self.assertEqual(discussion["action"], "confirm")
        self.assertEqual(self.client_as("tea1").post(f"/api/pgy/course-records/{discussion['recordId']}/confirm").status_code, 404)
        self.assertEqual(stu.post(f"/api/pgy/course-records/{discussion['recordId']}/confirm").status_code, 200)
        self.assertTrue(self.steps()["discussion"]["done"])
        # DOPS 未達標 → 安排重評 → 舊紀錄保留。
        fail = {"courseId": "pgy-1", "learner": "stu1", "kind": "dops", "ratings": [{"rating": 3}] * 6}
        self.assertEqual(tea.post("/api/pgy/course-records/evaluate", json=fail).get_json()["passed"], False)
        dops = self.steps()["dops"]
        self.assertTrue(dops["failed"])
        self.assertEqual(tea.post(f"/api/pgy/course-records/{dops['recordId']}/reassess").status_code, 200)
        ok = {**fail, "ratings": [{"rating": 5}] * 6}
        self.assertTrue(tea.post("/api/pgy/course-records/evaluate", json=ok).get_json()["passed"])
        dops = self.steps()["dops"]
        self.assertEqual(dops["history"][0]["score"], 60)
        stu.post(f"/api/pgy/course-records/{dops['recordId']}/confirm")
        data = stu.get("/api/learn/course/pgy-1?view=learner").get_json()
        self.assertTrue(data["completed"])
        passport = stu.get("/api/learn/passport?view=learner").get_json()
        item = next(i for i in passport["items"] if i["id"] == "pgy-1")
        self.assertTrue(item["done"])
        self.assertEqual(item["href"], "/c/pgy-1")
        # 學員進度大表：本組老師可看、別組老師與學員不行；可下載 CSV；可看個人護照。
        grid = tea.get("/api/progress/grid?area=pgy&group=grpBio").get_json()
        row = next(r for r in grid["rows"] if r["username"] == "stu1")
        self.assertEqual(row["cells"]["pgy-1"]["status"], "done")
        self.assertEqual(self.client_as("tea2").get("/api/progress/grid?area=pgy&group=grpBio").status_code, 403)
        self.assertEqual(stu.get("/api/progress/grid?area=pgy&group=grpBio").status_code, 403)
        self.assertEqual(self.client_as("adm1").get("/api/progress/grid?area=pgy&group=grpBio").status_code, 200)
        csv_text = tea.get("/api/progress/grid.csv?area=pgy&group=grpBio").get_data(as_text=True)
        self.assertIn("PGY 生化", csv_text)
        self.assertIn("已完成", csv_text)
        self.assertEqual(tea.get("/api/progress/learner?username=stu1&view=learner").get_json()["done"], 1)
        self.assertEqual(self.client_as("tea2").get("/api/progress/learner?username=stu1").status_code, 403)


if __name__ == "__main__":
    unittest.main()


class EvaluatePageStaticTests(unittest.TestCase):
    def test_evaluate_page_and_shell_link(self):
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        html = (root / "static" / "evaluate.html").read_text(encoding="utf-8")
        self.assertIn("/app/evaluate.js", html)
        shell = (root / "static" / "app" / "shell.js").read_text(encoding="utf-8")
        self.assertIn("signing: '/evaluate'", shell)
        script = (root / "static" / "app" / "evaluate.js").read_text(encoding="utf-8")
        self.assertIn("安排重評", script)
        self.assertNotIn("MutationObserver", script)
        course = (root / "static" / "app" / "course.js").read_text(encoding="utf-8")
        self.assertIn("我已閱讀，確認", course)

