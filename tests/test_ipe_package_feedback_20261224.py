"""2026-12-24: 跨領域評核（IPE）、評鑑資料打包、課程回饋。"""
import io
import unittest
import zipfile

import docx
import openpyxl

import test_pgy_course_steps_20261209 as base


class IpePackageFeedbackTests(base.PgyCourseStepTests):
    def test_full_flow(self):
        from teacher_app.courses import repository as courses

        courses.set_pgy_steps("pgy-1", ["dops", "ipe"])
        stu, tea = self.client_as("stu1"), self.client_as("tea1")
        write, evaluate = "/api/pgy/course/pgy-1/discussion", "/api/pgy/course-records/evaluate"
        text = "=和護理師、藥師一起照護病人，學到檢驗危急值的通報"
        # 前一步還沒完成，不能先寫；這門課沒有的步驟也不能寫。
        self.assertEqual(stu.post(write, json={"kind": "ipe", "text": text}).status_code, 409)
        self.assertEqual(stu.post(write, json={"text": text}).status_code, 400)
        # DOPS 未達標 → 重評達標 → 學員確認。
        dops = {"courseId": "pgy-1", "learner": "stu1", "kind": "dops"}
        self.assertFalse(tea.post(evaluate, json={**dops, "ratings": [{"rating": 3}] * 6}).get_json()["passed"])
        tea.post(f"/api/pgy/course-records/{self.steps()['dops']['recordId']}/reassess")
        done = tea.post(evaluate, json={**dops, "ratings": [{"rating": 4}] * 6}).get_json()
        self.assertEqual((done["score"], done["passed"]), (80, True))
        stu.post(f"/api/pgy/course-records/{self.steps()['dops']['recordId']}/confirm")

        self.assertEqual(self.steps()["ipe"]["action"], "write")
        todo = stu.get("/api/training-command-center?persona=learner").get_json()["items"]
        self.assertIn("填跨領域心得", {i.get("actionLabel") for i in todo})
        self.assertEqual(stu.post("/api/pgy/course/pgy-1/discussion-draft", json={"kind": "ipe", "text": "草稿"}).status_code, 200)
        self.assertEqual(self.steps()["ipe"]["draft"], "草稿")
        ipe = {"courseId": "pgy-1", "learner": "stu1", "kind": "ipe", "ratings": [{"rating": r} for r in (5, 4, 3, 3)]}
        self.assertEqual(tea.post(evaluate, json=ipe).status_code, 400)  # 學員還沒寫
        self.assertEqual(stu.post(write, json={"kind": "ipe", "text": text}).status_code, 200)
        item = next(i for i in tea.get("/api/pgy/course-records/pending").get_json()["items"] if i["kind"] == "ipe")
        self.assertEqual((item["weights"], item["record"]["learnerText"]), ([30, 30, 20, 20], text))
        # 5×6 + 4×6 + 3×4 + 3×4 = 78；未加權平均是 75。
        result = tea.post(evaluate, json=ipe).get_json()
        self.assertEqual((result["score"], result["passed"]), (78, False))
        # 重評：學員重寫，舊紀錄保留。
        tea.post(f"/api/pgy/course-records/{self.steps()['ipe']['recordId']}/reassess")
        self.assertEqual(self.steps()["ipe"]["action"], "write")
        stu.post(write, json={"kind": "ipe", "text": text + "（重寫）"})
        ipe["ratings"] = [{"rating": 4}] * 4
        self.assertTrue(tea.post(evaluate, json=ipe).get_json()["passed"])
        step = self.steps()["ipe"]
        stu.post(f"/api/pgy/course-records/{step['recordId']}/confirm")
        self.assertTrue(stu.get("/api/learn/course/pgy-1?view=learner").get_json()["completed"])
        self.assertEqual(len(stu.get("/api/learn/passport?view=learner").get_json()["items"][0]["evaluations"]), 2)
        word = docx.Document(io.BytesIO(stu.get(f"/api/pgy/course-records/{step['recordId']}/word").data))
        cells = [c.text for t in word.tables for r in t.rows for c in r.cells]
        self.assertIn("跨領域溝通（占 30%）：4 分", "\n".join(cells))

        # 課程回饋：老師看平均與份數，不含文字與姓名。
        self.assertEqual(stu.put("/api/course-feedback/pgy-1", json={"rating": 4, "comment": "不可外流的留言"}).status_code, 200)
        grid = tea.get("/api/progress/grid?area=pgy&group=grpBio")
        self.assertEqual(grid.get_json()["courses"][0]["feedback"], {"count": 1, "average": 4.0})
        self.assertNotIn("不可外流的留言", grid.get_data(as_text=True))
        self.assertEqual(tea.get("/api/course-feedback/pgy-1/summary").status_code, 200)

        # 評鑑資料打包
        url = "/api/progress/review-package.zip?area=pgy&group=grpBio"
        self.assertEqual(stu.get(url).status_code, 403)
        self.assertEqual(self.client_as("tea2").get(url).status_code, 403)
        self.assertEqual(tea.get(url + "&from=2026-05-01&to=2026-01-01").status_code, 400)
        self.assertEqual(self.app.test_client().get(url).status_code, 401)
        response = tea.get(url)
        self.assertEqual(response.status_code, 200)
        archive = zipfile.ZipFile(io.BytesIO(response.data))
        words = [n for n in archive.namelist() if n.startswith("02_評核表/") and n.endswith(".docx")]
        self.assertEqual(len(words), 4, archive.namelist())
        book = openpyxl.load_workbook(io.BytesIO(archive.read("00_總表.xlsx")))
        self.assertEqual(book["完成率"]["E2"].value, 1)
        rows = list(book["評核紀錄"].iter_rows(min_row=2, values_only=True))
        self.assertEqual(len(rows), 4)
        follow = [r[-1] for r in book["未通過與補訓"].iter_rows(min_row=2, values_only=True)]
        self.assertEqual(len([x for x in follow if "達標" in x and "尚未" not in x]), 2)
        self.assertNotIn("不可外流的留言", " ".join(str(c.value) for s in book for r in s for c in r))
        self.assertIn("沒有附計畫表", " ".join(str(c.value) for c in book["說明"]["A"]))
        # 期間外：沒有評核表。
        old = zipfile.ZipFile(io.BytesIO(tea.get(url + "&from=2020-01-01&to=2020-12-31").data))
        self.assertEqual(old.namelist(), ["00_總表.xlsx"])
        # 已停用的學員，期間內有紀錄仍要列出。
        from teacher_app.common import db
        with db.transaction() as (conn, _kind):
            conn.execute("UPDATE user_accounts SET active=0 WHERE username='stu1'")
        archive = zipfile.ZipFile(io.BytesIO(tea.get(url).data))
        book = openpyxl.load_workbook(io.BytesIO(archive.read("00_總表.xlsx")))
        self.assertEqual(book["完成率"]["F2"].value, "已停用")

    def test_plan_and_formula_safety(self):
        from teacher_app.learning import review_package
        from teacher_app.pgy import training_plan

        self.assertEqual(training_plan.steps_from_record("跨領域團隊合作照護訓練紀錄"), ["ipe"])
        self.assertEqual(training_plan.steps_from_record("討論紀錄、IPE量化評分表"), ["discussion", "ipe"])
        self.assertEqual(training_plan.steps_from_record("RECIPE"), [])
        data = {key: [] for _n, key, _h, _w in review_package.SHEETS}
        data["feedback"] = [["=HYPERLINK(1)", 4.0, 1]]
        book = openpyxl.load_workbook(io.BytesIO(review_package.workbook(data, ["=1+1"])))
        self.assertEqual(book["課程回饋"]["A2"].data_type, "s")
        plan = {"year": "115", "title": "PGY", "content": {"stages": [{"stage": "生化", "duration": "", "assessments": ["DOPS"], "items": [{"name": "品管", "steps": ["ipe"]}]}]}}
        text = docx.Document(io.BytesIO(review_package.plan_docx(plan)))
        self.assertEqual(text.tables[0].rows[1].cells[4].text, "跨領域評核（IPE）")
