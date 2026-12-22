"""每日 MEGA 備份（2026-12 改版）。MEGA 只當「備份」，不當備援：學員一律從 R2 讀教材。

每天（GitHub Actions 排程，scripts/mega_backup.py）：
  1. 資料庫備份 → /TeacherBackup/db/teacher-db-YYYY-MM-DD.zip，只留最近 14 份。
  2. 已發布（active）且放在 R2 的教材 → /TeacherBackup/materials/<id>/<檔名>；已備份過的不重傳。
     未發布草稿不備份。
  3. 結果寫進 mega_backup_runs，系統狀態「MEGA 備份」卡顯示上次時間與數量，失敗亮黃燈。

上傳用官方 MEGAcmd（mega-login / mega-mkdir / mega-put / mega-ls / mega-rm）。
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Callable, Iterable

from teacher_app.common import db as common_db

ROOT = "/TeacherBackup"
KEEP_DB_COPIES = 14
_ready: set[str] = set()


def _key() -> str:
    return os.environ.get("DATABASE_URL") or os.environ.get("TEACHER_SQLITE_PATH") or "default"


def ensure_schema() -> None:
    if _key() in _ready:
        return
    with common_db.transaction() as (conn, _kind):
        conn.execute("""CREATE TABLE IF NOT EXISTS mega_backup_runs (
            id TEXT PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT NOT NULL DEFAULT '',
            ok INTEGER NOT NULL DEFAULT 0, db_file TEXT NOT NULL DEFAULT '', materials_copied INTEGER NOT NULL DEFAULT 0,
            materials_total INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '')""")
        conn.execute("""CREATE TABLE IF NOT EXISTS mega_backup_files (
            material_id TEXT PRIMARY KEY, storage_key TEXT NOT NULL, remote_path TEXT NOT NULL, copied_at TEXT NOT NULL)""")
    _ready.add(_key())


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


class MegaCmd:
    """Thin wrapper over the official MEGAcmd CLI."""

    def __init__(self, run: Callable[..., subprocess.CompletedProcess] | None = None):
        self._run = run or (lambda cmd, **kw: subprocess.run(cmd, capture_output=True, text=True, timeout=kw.get("timeout", 600)))
        self._logged_in = False

    def call(self, *args: str, check: bool = True, timeout: int = 600) -> str:
        done = self._run(list(args), timeout=timeout)
        if check and done.returncode != 0:
            raise RuntimeError(f"{args[0]} 失敗：{(done.stderr or done.stdout or '').strip()[-300:]}")
        return done.stdout or ""

    def login(self) -> None:
        if self._logged_in:
            return
        email, password = os.environ.get("MEGA_EMAIL", ""), os.environ.get("MEGA_PASSWORD", "")
        if not email or not password:
            raise RuntimeError("尚未設定 MEGA_EMAIL／MEGA_PASSWORD。")
        self.call("mega-login", email, password, check=False, timeout=120)
        self._logged_in = True

    def mkdir(self, path: str) -> None:
        self.call("mega-mkdir", "-p", path, check=False, timeout=120)

    def put(self, local: Path, remote_dir: str) -> None:
        self.mkdir(remote_dir)
        self.call("mega-put", str(local), remote_dir.rstrip("/") + "/")

    def ls(self, path: str) -> list[str]:
        return [line.strip() for line in self.call("mega-ls", path, check=False, timeout=120).splitlines() if line.strip()]

    def rm(self, path: str) -> None:
        self.call("mega-rm", "-f", path, check=False, timeout=120)


def published_r2_materials() -> list[dict[str, Any]]:
    with common_db.read_connection() as (conn, _kind):
        rows = common_db.fetch_all(conn, "SELECT id, filename, storage_backend, storage_key, active FROM materials")
    out = []
    for row in rows:
        active = str(row.get("active")).lower() in {"1", "true", "t"}
        if active and str(row.get("storage_backend") or "") == "r2" and row.get("storage_key"):
            out.append({"id": str(row["id"]), "filename": str(row.get("filename") or row["id"]), "key": str(row["storage_key"])})
    return out


def evaluation_photos() -> list[dict[str, Any]]:
    from teacher_app.pgy import record_photos

    return record_photos.backup_items()


def _already_copied() -> dict[str, str]:
    with common_db.read_connection() as (conn, _kind):
        rows = common_db.fetch_all(conn, "SELECT material_id, storage_key FROM mega_backup_files")
    return {str(r["material_id"]): str(r["storage_key"]) for r in rows}


def _r2_download(key: str, target: Path) -> None:
    from teacher_app.storage import providers

    providers.r2_client().download_file(providers.R2_BUCKET_NAME, key, str(target))


def _safe_name(value: str) -> str:
    keep = "".join(ch if ch.isalnum() or ch in "._- ()" else "_" for ch in value).strip()
    return keep[:150] or "file"


def run_backup(*, mega: MegaCmd | None = None, build_db: Callable[[], bytes] | None = None,
               download: Callable[[str, Path], None] | None = None, materials: Iterable[dict] | None = None,
               today: dt.date | None = None, time_budget: float = 3000) -> dict:
    ensure_schema()
    mega = mega or MegaCmd()
    download = download or _r2_download
    today = today or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    run_id = uuid.uuid4().hex
    started = _now()
    started_clock = dt.datetime.now()
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute(f"INSERT INTO mega_backup_runs (id, started_at) VALUES ({ph},{ph})", (run_id, started))
    result = {"ok": False, "dbFile": "", "copied": 0, "total": 0, "error": ""}
    try:
        mega.login()
        if build_db is None:
            from teacher_app.maintenance import backup as maintenance_backup

            build_db = lambda: maintenance_backup.zip_payload(maintenance_backup.build_backup())
        with tempfile.TemporaryDirectory() as tmp:
            db_name = f"teacher-db-{today.isoformat()}.zip"
            db_path = Path(tmp) / db_name
            db_path.write_bytes(build_db())
            mega.put(db_path, f"{ROOT}/db")
            result["dbFile"] = db_name
            old = sorted(n for n in mega.ls(f"{ROOT}/db") if n.startswith("teacher-db-") and n.endswith(".zip"))
            for name in old[:-KEEP_DB_COPIES]:
                mega.rm(f"{ROOT}/db/{name}")

            todo = list(materials if materials is not None else [*published_r2_materials(), *evaluation_photos()])
            done = _already_copied()
            result["total"] = len(todo)
            for item in todo:
                if done.get(item["id"]) == item["key"]:
                    continue
                if (dt.datetime.now() - started_clock).total_seconds() > time_budget:
                    result["error"] = "時間到，其餘教材明天繼續。"
                    break
                local = Path(tmp) / _safe_name(item["filename"])
                download(item["key"], local)
                remote_dir = f"{ROOT}/materials/{_safe_name(item['id'])}"
                mega.put(local, remote_dir)
                local.unlink(missing_ok=True)
                with common_db.transaction() as (conn, kind):
                    ph = common_db.placeholder(kind)
                    conn.execute(f"DELETE FROM mega_backup_files WHERE material_id={ph}", (item["id"],))
                    conn.execute(f"INSERT INTO mega_backup_files (material_id, storage_key, remote_path, copied_at) VALUES ({ph},{ph},{ph},{ph})",
                                 (item["id"], item["key"], f"{remote_dir}/{local.name}", _now()))
                result["copied"] += 1
        result["ok"] = not result["error"]
    except Exception as exc:  # noqa: BLE001 - recorded for the status card
        result["error"] = str(exc)[:500]
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute(
            f"UPDATE mega_backup_runs SET finished_at={ph}, ok={ph}, db_file={ph}, materials_copied={ph}, materials_total={ph}, error={ph} WHERE id={ph}",
            (_now(), int(result["ok"]), result["dbFile"], result["copied"], result["total"], result["error"], run_id),
        )
    return result


def last_run() -> dict | None:
    try:
        ensure_schema()
        with common_db.read_connection() as (conn, _kind):
            row = common_db.fetch_one(conn, "SELECT * FROM mega_backup_runs WHERE finished_at <> '' ORDER BY started_at DESC")
            copied = common_db.fetch_one(conn, "SELECT COUNT(*) AS n FROM mega_backup_files")
    except Exception:
        return None
    if not row:
        return None
    return {"finishedAt": row["finished_at"], "ok": bool(int(row.get("ok") or 0)), "dbFile": row.get("db_file") or "",
            "copied": int(row.get("materials_copied") or 0), "materialsBackedUp": int((copied or {}).get("n") or 0), "error": row.get("error") or ""}
