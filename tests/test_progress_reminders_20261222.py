"""2026-12-22: 提醒、評核參考資料、PGY 待辦，以及進度大表的查詢數。"""
import unittest
from unittest import mock

import test_pgy_course_steps_20261209 as base


class ReminderTests(base.PgyCourseStepTests):
    def test_full_flow(self):
        stu, tea, adm = self.client_as("stu1"), self.client_as("tea1"), self.client_as("adm1")
        remind = "/api/progress/remind"
        body = {"courseId": "pgy-1", "username": "stu1"}
        # 權限：學員、別組老師不能提醒；沒指派這門課的人不能被提醒。
        self.assertEqual(stu.post(remind, json=body).status_code, 403)
        self.assertEqual(self.client_as("tea2").post(remind, json=body).status_code, 403)
        self.assertEqual(tea.post(remind, json={**body, "username": "tea2"}).status_code, 404)

        todo = next(i for i in stu.get("/api/training-command-center").get_json()["items"] if i["kind"] == "pgy_step")
        self.assertEqual((todo["actionLabel"], todo["courseId"]), ("填討論紀錄", "pgy-1"))
        sent = tea.post(remind, json=body)
        self.assertEqual((sent.status_code, sent.get_json()["target"]), (200, "learner"))
        self.assertEqual(tea.post(remind, json=body).status_code, 409)  # 一天一次
        todo = next(i for i in stu.get("/api/training-command-center").get_json()["items"] if i["kind"] == "pgy_step")
        self.assertTrue(todo["reminded"])

        # 送出後輪到老師：改成提醒評核老師，老師的待辦也看得到。
        stu.post("/api/pgy/course/pgy-1/discussion", json={"text": "今天討論了品管規則與異常處理流程"})
        self.assertNotIn("pgy_step", [i["kind"] for i in stu.get("/api/training-command-center").get_json()["items"]])
        from teacher_app.auth import self_service

        from teacher_app.common import db as common_db
        with common_db.transaction() as (conn, _kind):
            conn.execute("UPDATE user_accounts SET email='t@example.com' WHERE username='tea1'")
        with mock.patch.object(self_service, "_send", return_value=True) as send:
            result = adm.post(remind, json=body).get_json()
        self.assertEqual((result["target"], result["emailed"]), ("teacher", 1))
        self.assertEqual(send.call_args.args[0], "t@example.com")
        summary = tea.get("/api/training-command-center").get_json()
        item = next(i for i in summary["items"] if i["kind"] == "pgy")
        self.assertEqual((item["href"], item["reminded"], summary["counts"]["pgy"]), ("/evaluate", True, 1))
        self.assertFalse([i for i in adm.get("/api/training-command-center").get_json()["items"] if i["kind"] == "pgy"])
        row = tea.get("/api/progress/grid?area=pgy&group=grpBio").get_json()["rows"][0]
        self.assertTrue(row["cells"]["pgy-1"]["remindedAt"])

        # 參考資料：本組臨床教師可看，其他人不行。
        context = "/api/pgy/course-records/context?courseId=pgy-1&learner=stu1"
        self.assertEqual(tea.get(context).get_json()["history"], [])
        for other in (stu, self.client_as("tea2"), adm):
            self.assertEqual(other.get(context).status_code, 403)

    def test_context_lists_wrong_answers(self):
        from teacher_app.learning import page_routes
        from teacher_app.pgy import course_steps

        record = {"id": "r1", "quizCategoryId": "q1", "score": 50, "timestamp": "2026-12-01T00:00:00",
                  "answersDetail": [{"questionText": "採血管？", "userAnswer": "A", "correctAnswer": "B. 藍頭", "isCorrect": False},
                                    {"questionText": "對的題目", "isCorrect": True}, {"questionText": "問答", "isCorrect": None}]}
        page = {"area": "pgy", "group": "grpBio", "steps": [{"kind": "exam", "id": "q1", "title": "期末"}]}
        with self.app.app_context(), mock.patch.object(page_routes, "course_page", return_value=page), \
                mock.patch.object(page_routes, "_progress", return_value={"records": [record, {**record, "id": "r2"}]}):
            data = course_steps.evaluation_context({"username": "tea1", "roles": ["clinical_teacher"], "preferredGroup": "grpBio"}, "pgy-1", "stu1")
        self.assertEqual(data["wrong"], [{"question": "採血管？", "answer": "A", "correct": "B. 藍頭"}])
        self.assertEqual(len(data["exams"]), 2)


class GridQueryBudgetTests(base.PgyCourseStepTests):
    def test_full_flow(self):
        """多一門課不能讓每位學員都多查好幾次資料庫。"""
        from teacher_app.auth import repository as auth_repository
        from teacher_app.auth import service as auth_service
        from teacher_app.common import db as common_db
        from teacher_app.courses import repository as courses
        from teacher_app.learning import assignment_service

        admin = auth_service.public_user(auth_repository.find_user("adm1"), include_roles=True)
        tea = self.client_as("tea1")

        def connections():
            count = []
            original = common_db.get_connection
            with mock.patch.object(common_db, "get_connection", side_effect=lambda: count.append(1) or original()):
                data = tea.get("/api/progress/grid?area=pgy&group=grpBio").get_json()
            return len(count), data

        connections()
        before, _ = connections()
        for index in range(8):
            course_id = f"extra-{index}"
            courses.create_course(course_id=course_id, area="pgy", group="grpBio", title=course_id, description="", date_added="2026-12-22 10:00", active=True, lifecycle_status="published")
            courses.set_pgy_steps(course_id, ["dops"])
            assignment_service.create_assignment(admin, {"courseId": course_id, "assigneeType": "user", "assigneeKey": "stu1", "requirement": "required"})
        after, data = connections()
        print("grid connections", before, after)
        self.assertEqual(len(data["courses"]), 9)
        self.assertLessEqual(after - before, 8 * 2)


if __name__ == "__main__":
    unittest.main()
