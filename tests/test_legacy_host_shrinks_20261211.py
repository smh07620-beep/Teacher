"""2026-12 總清理：legacy_host.py 行數只能減少（目標 < 1,000 行，最後整檔刪除）。

改到哪塊就把那塊搬進 teacher_app/ 的對應模組；搬完後把下面的上限調成新的行數。
"""
import unittest
from pathlib import Path

MAX_LINES = 6901


class LegacyHostShrinksTests(unittest.TestCase):
    def test_legacy_host_never_grows(self):
        path = Path(__file__).resolve().parents[1] / "teacher_app" / "legacy_host.py"
        lines = path.read_text(encoding="utf-8").count("\n")
        self.assertLessEqual(lines, MAX_LINES, f"legacy_host.py 變成 {lines} 行（上限 {MAX_LINES}）；新功能請放進 teacher_app/ 的模組。")
