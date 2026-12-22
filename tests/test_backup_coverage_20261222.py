"""2026-12-22: 備份要含所有訓練佐證；JSON 欄位與壞列不能讓還原默默失敗。"""
import json
import os
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

from teacher_app.maintenance import backup

ROOT = Path(__file__).resolve().parents[1]


class BackupCoverageTests(unittest.TestCase):
    def test_every_table_is_either_backed_up_or_deliberately_excluded(self):
        found = set()
        for path in (ROOT / "teacher_app").rglob("*.py"):
            found |= set(re.findall(r"CREATE TABLE IF NOT EXISTS ([a-z][a-z0-9_]+)", path.read_text(encoding="utf-8")))
        self.assertIn("pgy_course_records", found)
        self.assertEqual(sorted(found - set(backup.DEFAULT_TABLES) - backup.EXCLUDED_TABLES), [],
                         "新資料表要加進 backup.DEFAULT_TABLES，或說明原因後加進 EXCLUDED_TABLES")
        self.assertFalse(set(backup.DEFAULT_TABLES) & backup.EXCLUDED_TABLES)

    def test_restore_reports_rows_it_could_not_write(self):
        path = str(Path(tempfile.mkdtemp()) / "r.db")

        def connect():
            conn = sqlite3.connect(path)
            conn.row_factory = sqlite3.Row
            conn.isolation_level = None
            return conn, "sqlite"

        conn, _ = connect()
        conn.execute("CREATE TABLE exam_records (id TEXT PRIMARY KEY, answers_detail TEXT)")
        conn.close()
        failures = {}
        payload = {"tables": {"exam_records": [{"id": "a", "answers_detail": [{"q": 1}]}, {"id": 2 ** 70, "answers_detail": "x"}]}}
        self.assertEqual(backup.restore_backup(payload, connect, failures=failures), {"exam_records": 1})
        self.assertEqual(failures, {"exam_records": 1})
        conn, _ = connect()
        self.assertEqual(json.loads(conn.execute("SELECT answers_detail FROM exam_records").fetchone()[0]), [{"q": 1}])
        conn.close()

    @unittest.skipUnless(os.environ.get("TEACHER_TEST_POSTGRES_URL"), "needs a scratch PostgreSQL")
    def test_postgres_jsonb_and_bad_rows(self):
        import psycopg
        from psycopg.rows import dict_row

        def connect():
            return psycopg.connect(os.environ["TEACHER_TEST_POSTGRES_URL"], autocommit=True, row_factory=dict_row,
                                   options="-c search_path=backup_probe"), "postgres"

        conn, _ = connect()
        conn.execute("DROP SCHEMA IF EXISTS backup_probe CASCADE")
        conn.execute("CREATE SCHEMA backup_probe")
        conn.execute("CREATE TABLE exam_records (id TEXT PRIMARY KEY, score INTEGER, answers_detail JSONB)")
        original = backup._existing_tables
        backup._existing_tables = lambda _conn, _kind: {"exam_records"}
        try:
            failures = {}
            rows = [{"id": "bad", "score": "not-a-number", "answers_detail": []}, {"id": "ok", "score": 90, "answers_detail": [{"q": 1}]}]
            restored = backup.restore_backup({"tables": {"exam_records": rows}}, connect, failures=failures)
            self.assertEqual((restored, failures), ({"exam_records": 1}, {"exam_records": 1}))
            self.assertEqual(conn.execute("SELECT id, answers_detail FROM exam_records").fetchall(), [{"id": "ok", "answers_detail": [{"q": 1}]}])
        finally:
            backup._existing_tables = original
            conn.execute("DROP SCHEMA backup_probe CASCADE")
            conn.close()


if __name__ == "__main__":
    unittest.main()
