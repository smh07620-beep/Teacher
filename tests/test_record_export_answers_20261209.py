"""2026-12-09 · 存查考核表：選項亂序後，印出的作答與正確答案仍必須正確；舊紀錄要先提醒。"""
import json
import subprocess
import unittest
from pathlib import Path

from teacher_app.exams import grading, option_order
from teacher_app.exams import record_snapshot as rs

ROOT = Path(__file__).resolve().parents[1]

QUESTIONS = [
    {"question": "下列採血管\n何者應最先抽？", "questionType": "choice",
     "options": ["紫頭", "藍頭", "紅頭", "綠頭"], "correct": 1, "optionOrder": [2, 0, 3, 1]},
    {"question": "哪些需空腹？", "questionType": "multi", "options": ["血糖", "CBC", "三酸甘油酯"],
     "answerConfig": {"correctIndices": [0, 2]}, "optionOrder": [1, 2, 0]},
]


class ShuffledExportTests(unittest.TestCase):
    def test_shuffled_answers_export_in_teacher_order_with_key(self):
        # Learner saw: Q1 [紅頭, 紫頭, 綠頭, 藍頭] and picked 藍頭 (shown index 3);
        # Q2 [CBC, 三酸甘油酯, 血糖] and picked 三酸甘油酯 + 血糖 (shown 1, 2).
        shown = [3, [1, 2]]
        answers = [option_order.to_original(q, a) for q, a in zip(QUESTIONS, shown)]
        result = grading.grade_attempt(QUESTIONS, answers, 80)
        record = {"id": "attempt-x", "answersDetail": result["answersDetail"]}
        rs.attach_question_details([record], {"attempt-x": QUESTIONS})
        q1, q2 = record["answersDetail"]
        self.assertEqual(q1["userAnswer"], "B")
        self.assertIs(q1["isCorrect"], True)
        self.assertEqual(q1["options"], ["紫頭", "藍頭", "紅頭", "綠頭"])
        self.assertEqual(q1["correctAnswer"], "B. 藍頭")
        self.assertEqual(q2["userAnswer"], "A、C")
        self.assertEqual(q2["correctAnswer"], "A. 血糖、C. 三酸甘油酯")

    def test_whitespace_differences_still_attach(self):
        record = {"id": "attempt-y", "answersDetail": [
            {"num": 1, "questionText": "下列採血管 何者應最先抽？", "userAnswer": "A", "isCorrect": False}]}
        rs.attach_question_details([record], {"attempt-y": QUESTIONS[:1]})
        self.assertEqual(record["answersDetail"][0]["correctAnswer"], "B. 藍頭")

    def test_old_records_are_flagged_before_export(self):
        script = r"""
        global.window = {confirm: () => false};
        const fs = require('fs');
        const src = fs.readFileSync('static/admin-results-export.js', 'utf8');
        const start = src.indexOf('const OPTION_TYPES');
        const end = src.indexOf('window.buildRecordDocPayload');
        new Function('window', src.slice(start, end))(window);
        const fresh = {name:'甲', answersDetail:[{questionType:'choice', options:['a','b']}, {questionType:'essay'}]};
        const old = {name:'乙', answersDetail:[{questionType:'choice', userAnswer:'B'}]};
        console.log(JSON.stringify([
          window.recordMissingOptions(fresh), window.recordMissingOptions(old),
          window.confirmIncompleteExport([fresh]), window.confirmIncompleteExport([fresh, old])]));
        """
        out = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [False, True, True, False])

    def test_every_export_button_checks_first(self):
        batch = (ROOT / "static" / "admin-results-batch-export-1106.js").read_text(encoding="utf-8")
        self.assertEqual(batch.count("confirmIncompleteExport(rows)"), 2)
        single = (ROOT / "static" / "admin-results-export.js").read_text(encoding="utf-8")
        self.assertIn("confirmIncompleteExport([rec])", single)


if __name__ == "__main__":
    unittest.main()
