"""2026-12 redesign: learner home / group page / course page."""
import datetime
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"


class LearnerPagesApiTests(unittest.TestCase):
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
        from teacher_app.materials import repository as materials
        from teacher_app.learning import assignment_service

        cls.app = create_app()
        with cls.app.app_context():
            for username, roles, group in (("adm1", ["education_admin"], "grpBio"), ("stu1", ["student"], "grpBio"), ("stu2", ["student"], "grpBio")):
                accounts.create_account({"username": username, "password": "pass1234", "name": username, "empId": username.upper(),
                                         "roles": roles, "role": roles[0], "preferredArea": "internal", "preferredGroup": group})
            now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            for cid, title in (("course-a", "甲課程"), ("course-b", "乙課程")):
                courses.create_course(course_id=cid, area="internal", group="grpBio", title=title, description="", date_added=now, active=True, lifecycle_status="published")
                for i in range(2):
                    materials.insert_material({"id": f"{cid}-m{i}", "filename": "x.pdf", "title": f"{title}教材{i}", "description": "", "category": "",
                                               "group_key": "grpBio", "training_area": "internal", "course_id": cid, "folder": "", "page_count": 2,
                                               "date_added": now, "storage_filename": "x.pdf", "storage_backend": "local", "storage_key": "",
                                               "slides_prefix": "", "storage_meta": "{}", "material_type": "pdf", "atlas_meta": "{}", "active": True, "audience_scope": "all"})
            materials.insert_material({"id": "ref-1", "filename": "sop.pdf", "title": "急診 SOP", "description": "", "category": "", "group_key": "grpBio",
                                       "training_area": "internal", "course_id": "", "folder": "", "page_count": 1, "date_added": now,
                                       "storage_filename": "x.pdf", "storage_backend": "local", "storage_key": "", "slides_prefix": "",
                                       "storage_meta": "{}", "material_type": "pdf", "atlas_meta": "{}", "active": True, "audience_scope": "all"})
            from teacher_app.auth import service as auth_service
            from teacher_app.auth import repository as auth_repository
            admin = auth_service.public_user(auth_repository.find_user("adm1"), include_roles=True)
            assignment_service.create_assignment(admin, {"courseId": "course-a", "assigneeType": "user", "assigneeKey": "stu1", "requirement": "required"})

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
        return client

    def test_group_page_shows_only_assigned_courses_plus_references(self):
        data = self.client_as("stu1").get("/api/learn/group?area=internal&group=grpBio&view=learner").get_json()
        self.assertEqual([c["id"] for c in data["courses"]], ["course-a"])
        course = data["courses"][0]
        self.assertEqual(course["status"], "new")
        self.assertEqual(course["next"]["href"], "/c/course-a")
        self.assertEqual(data["urgent"]["id"], "course-a")
        self.assertEqual([r["id"] for r in data["references"]], ["ref-1"])
        self.assertEqual(data["groupLabel"], "生化組")

    def test_other_student_sees_no_course(self):
        data = self.client_as("stu2").get("/api/learn/group?area=internal&group=grpBio&view=learner").get_json()
        self.assertEqual(data["courses"], [])

    def test_course_page_steps_and_gate(self):
        client = self.client_as("stu1")
        data = client.get("/api/learn/course/course-a?view=learner").get_json()
        self.assertEqual([s["kind"] for s in data["steps"]], ["material", "material"])
        self.assertEqual(data["next"], 0)
        self.assertTrue(data["steps"][0]["href"].startswith("/system?"))
        self.assertIn("from=course", data["steps"][0]["href"])
        self.assertIn("courseId=course-a", data["steps"][0]["href"])

    def test_unassigned_course_is_refused(self):
        response = self.client_as("stu2").get("/api/learn/course/course-a?view=learner")
        self.assertEqual(response.status_code, 403)

    def test_pages_require_login(self):
        self.assertEqual(self.app.test_client().get("/api/learn/group").status_code, 401)
        self.assertEqual(self.app.test_client().get("/g/grpBio").status_code, 302)
        self.assertEqual(self.client_as("stu1").get("/c/course-a").status_code, 200)


class LearnerPagesFrontendContractTests(unittest.TestCase):
    def test_home_order_and_no_summary_cards(self):
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        order = [html.index(token) for token in ('id="home-first"', 'id="home-todos"', 'id="home-passport"', 'id="groups"', 'id="home-latest"')]
        self.assertEqual(order, sorted(order))
        self.assertNotIn("phase3-stats", html)
        for group in ("grpBio", "grpMicro", "grpSero", "grpBB", "grpBact", "grpHema"):
            self.assertIn(f'href="/g/{group}?area=internal"', html)

    def test_home_reuses_shell_todos_instead_of_fetching_again(self):
        js = (STATIC / "app" / "home.js").read_text(encoding="utf-8")
        self.assertIn("ui:todos", js)
        self.assertNotIn("training-command-center", js)

    def test_one_primary_button_per_course_page_and_no_inline_styles(self):
        for name in ("group.js", "course.js", "home.js"):
            js = (STATIC / "app" / name).read_text(encoding="utf-8")
            self.assertNotIn("style=", js, name)
            self.assertNotIn("考卷", js, name)
        course = (STATIC / "app" / "course.js").read_text(encoding="utf-8")
        self.assertIn("state === 'next' ? ' ui-btn-primary'", course)

    def test_reader_returns_to_course_page(self):
        bridge = (STATIC / "app" / "system-bridge.js").read_text(encoding="utf-8")
        self.assertIn("teacher:reader-changed", bridge)
        self.assertIn("?after=reader", bridge)
        self.assertIn("/app/system-bridge.js", (STATIC / "system.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
