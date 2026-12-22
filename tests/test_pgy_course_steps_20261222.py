"""2026-12-22: 重評次數、關鍵項目把關、討論暫存、逾期。"""
import datetime
import unittest

import test_pgy_course_steps_20261209 as base


class PgyCourseStepFixes(base.PgyCourseStepTests):
    EVAL = "/api/pgy/course-records/evaluate"

    def test_full_flow(self):
        stu, tea = self.client_as("stu1"), self.client_as("tea1")
        talk, draft = "/api/pgy/course/pgy-1/discussion", "/api/pgy/course/pgy-1/discussion-draft"
        # 暫存：只有本人看得到、不會變成待評核；沒被指派的人不能存。
        self.assertEqual(stu.post(draft, json={"text": "寫到一半"}).status_code, 200)
        self.assertEqual(self.steps()["discussion"]["draft"], "寫到一半")
        self.assertEqual(tea.post(draft, json={"text": "x"}).status_code, 403)
        self.assertEqual([i for i in tea.get("/api/pgy/course-records/pending").get_json()["items"] if i["kind"] == "discussion"], [])
        stu.post(talk, json={"text": "第一次寫的討論內容與心得"})
        self.assertEqual(stu.post(draft, json={"text": "y"}).status_code, 409)
        body = {"courseId": "pgy-1", "learner": "stu1", "kind": "discussion", "score": 60, "feedback": "再加強"}
        first = tea.post(self.EVAL, json=body).get_json()
        tea.post(f"/api/pgy/course-records/{first['id']}/reassess")
        self.assertEqual(self.steps()["discussion"]["draft"], "")
        stu.post(talk, json={"text": "第二次重寫的討論內容與心得"})
        from teacher_app.pgy import course_steps

        self.assertEqual([r["attempt"] for r in course_steps.records_for("pgy-1", "stu1")], [1, 2])
        second = tea.post(self.EVAL, json={**body, "score": 90}).get_json()
        stu.post(f"/api/pgy/course-records/{second['id']}/confirm")
        # 關鍵項目低於 3 分：總分達標仍不通過，且表單看得到原因。
        dops = {"courseId": "pgy-1", "learner": "stu1", "kind": "dops"}
        result = tea.post(self.EVAL, json={**dops, "ratings": [{"rating": v} for v in (5, 5, 1, 5, 5, 5)]}).get_json()
        self.assertEqual((result["score"], result["passed"]), (87, False))
        self.assertIn("安全與感染管制", self.steps()["dops"]["detail"])
        from teacher_app.pgy import course_record_export as export

        self.assertIn("關鍵項目", export.record_fields(export._get_record(result["id"]))["passed"])
        self.assertEqual(tea.post(f"/api/pgy/course-records/{result['id']}/reassess").status_code, 200)
        # 指派期限已過：課程頁與進度大表都要看得到逾期。
        from teacher_app.common import db as common_db

        past = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=2)).isoformat()
        with common_db.transaction() as (conn, _kind):
            conn.execute("UPDATE learning_assignments SET due_at=?", (past,))
        self.assertTrue(stu.get("/api/learn/course/pgy-1?view=learner").get_json()["overdue"])
        row = tea.get("/api/progress/grid?area=pgy&group=grpBio").get_json()["rows"][0]
        self.assertTrue(row["problem"])
        self.assertIn("逾期", row["cells"]["pgy-1"]["label"])
        self.assertEqual(row["cells"]["pgy-1"]["status"], "waiting")
        ok = tea.post(self.EVAL, json={**dops, "ratings": [{"rating": v} for v in (3, 5, 3, 5, 5, 5)]}).get_json()
        self.assertTrue(ok["passed"])
        self.assertEqual(self.steps()["dops"]["history"][0]["attempt"], 1)


if __name__ == "__main__":
    unittest.main()
