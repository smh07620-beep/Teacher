"""2026-12: 每日 MEGA 備份——資料庫、已發布教材、只留 14 份、失敗記錄。"""
import datetime as dt
import os
import subprocess
import tempfile
import unittest


class FakeMega:
    def __init__(self):
        self.files = {}
        self.fail = False

    def __call__(self, cmd, timeout=0):
        name = cmd[0]
        if name == "mega-put":
            if self.fail:
                return subprocess.CompletedProcess(cmd, 1, "", "quota")
            folder = cmd[2].rstrip("/")
            self.files.setdefault(folder, set()).add(os.path.basename(cmd[1]))
        elif name == "mega-ls":
            return subprocess.CompletedProcess(cmd, 0, "\n".join(sorted(self.files.get(cmd[1], set()))), "")
        elif name == "mega-rm":
            folder, _, base = cmd[2].rpartition("/")
            self.files.get(folder, set()).discard(base)
        return subprocess.CompletedProcess(cmd, 0, "", "")


class MegaBackupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.old = {k: os.environ.get(k) for k in ("TEACHER_SQLITE_PATH", "DATABASE_URL", "MEGA_EMAIL", "MEGA_PASSWORD")}
        os.environ.pop("DATABASE_URL", None)
        os.environ["TEACHER_SQLITE_PATH"] = f"{cls.tmp}/t.db"
        os.environ["MEGA_EMAIL"] = "a@b.c"
        os.environ["MEGA_PASSWORD"] = "x"

    @classmethod
    def tearDownClass(cls):
        for key, value in cls.old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_backup_rotation_and_incremental_materials(self):
        from teacher_app.maintenance import mega_backup

        fake = FakeMega()
        downloads = []
        materials = [{"id": "m1", "filename": "a.pdf", "key": "k1"}, {"id": "m2", "filename": "b.pdf", "key": "k2"}]

        def download(key, target):
            downloads.append(key)
            target.write_bytes(b"pdf")

        for day in range(16):
            result = mega_backup.run_backup(mega=mega_backup.MegaCmd(fake), build_db=lambda: b"zip", download=download,
                                            materials=materials, today=dt.date(2026, 12, 1) + dt.timedelta(days=day))
            self.assertTrue(result["ok"], result)
        self.assertEqual(len(fake.files["/TeacherBackup/db"]), 14)
        self.assertNotIn("teacher-db-2026-12-01.zip", fake.files["/TeacherBackup/db"])
        self.assertEqual(downloads, ["k1", "k2"])  # 已備份過的不重傳
        run = mega_backup.last_run()
        self.assertTrue(run["ok"])
        self.assertEqual(run["materialsBackedUp"], 2)

        fake.fail = True
        failed = mega_backup.run_backup(mega=mega_backup.MegaCmd(fake), build_db=lambda: b"zip", download=download, materials=[])
        self.assertFalse(failed["ok"])
        self.assertIn("mega-put", failed["error"])
        self.assertFalse(mega_backup.last_run()["ok"])


if __name__ == "__main__":
    unittest.main()
