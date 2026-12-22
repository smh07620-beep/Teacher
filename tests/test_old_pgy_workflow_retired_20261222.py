"""2026-12-22: 舊版 PGY 指派不再能從畫面新增；系統狀態顯示舊資料筆數。"""
import unittest
from pathlib import Path
from unittest import mock

from teacher_app.admin import console

ROOT = Path(__file__).resolve().parents[1]


class OldPgyWorkflowTests(unittest.TestCase):
    def test_no_create_entry_and_hidden_without_records(self):
        script = (ROOT / "static" / "pgy-workflow.js").read_text(encoding="utf-8")
        self.assertNotIn("pgywf-create", script)
        self.assertIn("section.hidden = !state.assignments.length", script)

    def test_status_light_tells_whether_old_records_exist(self):
        with mock.patch.object(console.common_db, "fetch_one", side_effect=[{"n": 2}, {"n": 0}]):
            self.assertIn("舊簽核流程 2 筆", console._old_pgy_light()["detail"])
        with mock.patch.object(console.common_db, "fetch_one", return_value={"n": 0}):
            self.assertIn("可以移除", console._old_pgy_light()["detail"])


if __name__ == "__main__":
    unittest.main()
