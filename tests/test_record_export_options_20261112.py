import json
import subprocess
import unittest
from pathlib import Path

from teacher_app.exams import record_snapshot as rs

ROOT = Path(__file__).resolve().parents[1]

CHOICE = {"question": "Q1？", "questionType": "choice", "options": ["甲", "乙", "丙", "丁"], "correct": 1,
          "optionOrder": [3, 2, 1, 0]}
MULTI = {"question": "Q2？", "questionType": "multi", "options": ["a", "b", "c"], "answerConfig": {"correctIndices": [0, 2]}}
FILL = {"question": "Q3？", "questionType": "fill", "answerConfig": {"acceptedAnswers": ["10 倍", "十倍"]}}


class RecordSnapshotTests(unittest.TestCase):
    def test_key_and_options_in_original_order(self):
        self.assertEqual(rs.option_texts(CHOICE), ["甲", "乙", "丙", "丁"])
        self.assertEqual(rs.correct_answer_text(CHOICE), "B. 乙")
        self.assertEqual(rs.correct_answer_text(MULTI), "A. a、C. c")
        self.assertEqual(rs.correct_answer_text(FILL), "10 倍、十倍")

    def test_attach_matches_by_position_and_stem(self):
        record = {"id": "attempt-1", "answersDetail": [
            {"num": 1, "questionText": "Q1？", "userAnswer": "B", "isCorrect": True},
            {"num": 2, "questionText": "不是同一題", "userAnswer": "A", "isCorrect": False},
        ]}
        rs.attach_question_details([record], {"attempt-1": [CHOICE, MULTI]})
        first, second = record["answersDetail"]
        self.assertEqual(first["options"], ["甲", "乙", "丙", "丁"])
        self.assertEqual(first["correctAnswer"], "B. 乙")
        self.assertNotIn("correctAnswer", second)  # stem mismatch: never attach another question's key

    def test_records_without_snapshot_are_untouched(self):
        record = {"id": "old-1", "answersDetail": [{"questionText": "Q1？"}]}
        rs.attach_question_details([record], {})
        self.assertEqual(record["answersDetail"], [{"questionText": "Q1？"}])

    def test_learner_paths_do_not_get_the_key(self):
        grading = (ROOT / "teacher_app" / "exams" / "grading.py").read_text(encoding="utf-8")
        self.assertNotIn("record_snapshot", grading)
        routes = (ROOT / "teacher_app" / "exams" / "record_routes.py").read_text(encoding="utf-8")
        self.assertIn("record_snapshot.attach_to_records(rows)", routes)

    def test_word_rows_have_options_and_answer_text(self):
        script = r"""
        global.window = {};
        const fs = require('fs');
        const src = fs.readFileSync('static/admin-results-export.js', 'utf8');
        const start = src.indexOf('const WORD_SHOW_CORRECT');
        const end = src.indexOf('window.buildRecordDocPayload');
        new Function('window', src.slice(start, end))(window);
        const rows = window.buildWordAnswerRows([
          {num:1, questionText:'Q1？', questionType:'choice', userAnswer:'C', isCorrect:false, options:['甲','乙','丙','丁'], correctAnswer:'B'},
          {num:2, questionText:'Q2？', questionType:'multi', userAnswer:'A、C', isCorrect:true, options:['a','b','c'], correctAnswer:'A、C'},
          {num:3, questionText:'舊紀錄', questionType:'choice', userAnswer:'B', isCorrect:true}
        ]);
        console.log(JSON.stringify(rows));
        """
        out = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        rows = json.loads(out)
        self.assertIn("(A) 甲\n(B) 乙\n(C) 丙\n(D) 丁", rows[0]["questionText"])
        self.assertEqual(rows[0]["userAnswer"], "C. 丙　✗ 錯誤（正確答案：B）")
        self.assertEqual(rows[1]["userAnswer"], "A. a；C. c　✓ 正確")
        self.assertEqual(rows[2]["questionText"], "舊紀錄")  # old record without snapshot still exports


if __name__ == "__main__":
    unittest.main()
