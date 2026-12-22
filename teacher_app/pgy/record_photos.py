"""實作評核附相片（2026-12-22）。

* 隨「送出評核」一起送：每筆最多 3 張，瀏覽器先縮小，伺服器再重新編碼成 JPEG（去除拍攝地點等 EXIF）。
* 檔案放目前的教材空間（正式站為 R2），資料表只存位置；看相片走權限檢查後的短效連結。
* 評核送出後不能增刪，和評核紀錄一起保留。

資料表 pgy_record_photos(id, record_id, storage_backend, storage_key, filename, byte_size, created_by, created_at)
GET /api/pgy/course-records/photos/<photo_id>
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any, Iterable, Mapping

from teacher_app.common import db as common_db

LOGGER = logging.getLogger(__name__)
MAX_PHOTOS = 3
MAX_BYTES = 6 * 1024 * 1024
MAX_PIXELS = 50_000_000
MAX_EDGE = 1600
_ready: set[str] = set()


class PhotoError(ValueError):
    """Plain message for the evaluator."""


def _key() -> str:
    return os.environ.get("DATABASE_URL") or os.environ.get("TEACHER_SQLITE_PATH") or "default"


def ensure_schema() -> None:
    if _key() in _ready:
        return
    with common_db.transaction() as (conn, _kind):
        conn.execute("""CREATE TABLE IF NOT EXISTS pgy_record_photos (
            id TEXT PRIMARY KEY, record_id TEXT NOT NULL, storage_backend TEXT NOT NULL,
            storage_key TEXT NOT NULL, filename TEXT NOT NULL, byte_size INTEGER NOT NULL DEFAULT 0,
            created_by TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""")
    _ready.add(_key())


def _jpeg(data_url: Any) -> bytes:
    from PIL import Image, ImageOps

    text = str(data_url or "")
    head, _, encoded = text.partition(",")
    if not head.startswith("data:image/") or not head.endswith(";base64") or len(encoded) > MAX_BYTES * 4 // 3 + 8:
        raise PhotoError("相片格式不正確或檔案太大，請重新選擇。")
    try:
        with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True)), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS:
                raise PhotoError("相片尺寸太大，請重新選擇。")
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((MAX_EDGE, MAX_EDGE))
            out = io.BytesIO()
            image.save(out, "JPEG", quality=82)
            return out.getvalue()
    except PhotoError:
        raise
    except Exception as exc:
        raise PhotoError("相片無法讀取，請重新選擇。") from exc


def prepare(photos: Any) -> list[bytes]:
    """Validate and re-encode before anything is written."""
    if not photos:
        return []
    if not isinstance(photos, list) or len(photos) > MAX_PHOTOS:
        raise PhotoError(f"每次評核最多附 {MAX_PHOTOS} 張相片。")
    return [_jpeg(item) for item in photos]


def store(runtime, images: Iterable[bytes]) -> list[dict]:
    """Upload files; a partial failure removes what was already uploaded."""
    saved: list[dict] = []
    try:
        for index, content in enumerate(images, start=1):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / f"photo-{index}.jpg"
                path.write_bytes(content)
                backend, key = runtime.store(path, "record-photo", path.name)
            saved.append({"storage_backend": backend, "storage_key": key, "filename": f"photo-{index}.jpg", "byte_size": len(content)})
    except Exception as exc:
        discard(runtime, saved)
        LOGGER.warning("evaluation photo upload failed error_type=%s", type(exc).__name__)
        raise PhotoError("相片上傳失敗，評核還沒送出，請再試一次或先移除相片。") from exc
    return saved


def discard(runtime, saved: Iterable[Mapping[str, Any]]) -> None:
    for row in saved:
        runtime.delete(row)


def insert(conn, kind: str, record_id: str, saved: Iterable[Mapping[str, Any]], username: str) -> None:
    ph = common_db.placeholder(kind)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    for row in saved:
        conn.execute(
            "INSERT INTO pgy_record_photos(id,record_id,storage_backend,storage_key,filename,byte_size,created_by,created_at) "
            f"VALUES({','.join([ph] * 8)})",
            (uuid.uuid4().hex, record_id, row["storage_backend"], row["storage_key"], row["filename"], row["byte_size"], username, now),
        )


def for_records(record_ids: Iterable[str]) -> dict[str, list[dict]]:
    ids = [str(item) for item in record_ids if item]
    if not ids:
        return {}
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        marks = ",".join([common_db.placeholder(kind)] * len(ids))
        rows = common_db.fetch_all(conn, f"SELECT * FROM pgy_record_photos WHERE record_id IN ({marks}) ORDER BY filename", tuple(ids))
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["record_id"], []).append(row)
    return grouped


def urls(rows: Iterable[Mapping[str, Any]]) -> list[str]:
    return [f"/api/pgy/course-records/photos/{row['id']}" for row in rows]


def get(photo_id: str) -> dict | None:
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        return common_db.fetch_one(conn, f"SELECT * FROM pgy_record_photos WHERE id={common_db.placeholder(kind)}", (photo_id,))


def backup_items() -> list[dict]:
    """Photos stored in R2, in the shape the daily MEGA backup copies."""
    ensure_schema()
    with common_db.read_connection() as (conn, _kind):
        rows = common_db.fetch_all(conn, "SELECT id, record_id, filename, storage_key FROM pgy_record_photos WHERE storage_backend='r2'")
    return [{"id": f"photo-{r['id']}", "filename": f"{r['record_id']}-{r['filename']}", "key": str(r["storage_key"])} for r in rows]
