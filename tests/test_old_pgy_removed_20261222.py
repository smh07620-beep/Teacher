"""2026-12-22：舊版 PGY 指派／簽核程式移除後，統計改讀課程評核紀錄。"""
from tests.test_pgy_course_steps_20261209 import PgyCourseStepTests as _Fixture


class OldPgyRemovedTests(_Fixture):
    test_full_flow = None

    def test_statistics_read_course_records_within_own_group(self):
        ratings = {"courseId": "pgy-1", "learner": "stu1", "kind": "discussion", "score": 90, "feedback": "很好"}
        self.client_as("stu1").post("/api/pgy/course/pgy-1/discussion", json={"text": "今天討論了品管規則與異常處理流程"})
        self.assertEqual(self.client_as("tea1").post("/api/pgy/course-records/evaluate", json=ratings).status_code, 200)

        from teacher_app.command_center.competency import build_competency_matrix

        def matrix(username, group):
            with self.app.app_context():
                data = build_competency_matrix({"username": username, "role": "clinical_teacher", "preferredGroup": group})
            return {row["empId"]: row for row in data["learners"]}

        row = matrix("tea1", "grpBio")["STU1"]
        self.assertEqual(row["competencies"]["discussion"]["latestScore"], 90)
        self.assertEqual(row["progress"]["assignmentsTotal"], 1)
        self.assertEqual(row["progress"]["assignmentsCompleted"], 0)
        self.assertNotIn("STU1", matrix("tea2", "grpHema"))

    def test_old_endpoints_are_gone(self):
        client = self.client_as("adm1")
        for url in ("/api/pgy/assignments", "/api/pgy-assessments", "/api/training-command-center/teacher-learners"):
            self.assertEqual(client.get(url).status_code, 404, url)


del _Fixture
