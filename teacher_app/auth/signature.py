"""教師簽名（2026-12 改版）：在帳號設定畫一次後保存，輸出評核表時套用。

GET    /api/account/signature   取得自己的簽名（PNG data URL）
PUT    /api/account/signature   儲存（{"image": "data:image/png;base64,..."}，上限 300KB）
DELETE /api/account/signature   清除

只存自己的；別人無法讀寫。輸出時由後端依評核者帳號讀取（get_signature）。
"""
from __future__ import annotations

import base64
import datetime as dt
import os

from flask import jsonify, request

from teacher_app.common import db as common_db

MAX_BYTES = 300 * 1024
PREFIX = "data:image/png;base64,"
_ready: set[str] = set()


def _key() -> str:
    return os.environ.get("DATABASE_URL") or os.environ.get("TEACHER_SQLITE_PATH") or "default"


def ensure_schema() -> None:
    if _key() in _ready:
        return
    with common_db.transaction() as (conn, _kind):
        conn.execute("CREATE TABLE IF NOT EXISTS user_signatures (username TEXT PRIMARY KEY, image TEXT NOT NULL, updated_at TEXT NOT NULL)")
    _ready.add(_key())


def get_signature(username: str) -> str:
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        row = common_db.fetch_one(conn, f"SELECT image FROM user_signatures WHERE username={ph}", (username,))
    return str((row or {}).get("image") or "")


def _valid(image: str) -> bool:
    if not image.startswith(PREFIX) or len(image) > MAX_BYTES * 4 // 3 + 64:
        return False
    try:
        raw = base64.b64decode(image[len(PREFIX):], validate=True)
    except ValueError:
        return False
    return raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) <= MAX_BYTES


def register_signature_routes(app):
    from teacher_app.learning.routes import _user

    def view():
        user, denied = _user(app)
        if denied:
            return denied
        username = str(user.get("username") or "")
        if request.method == "GET":
            return jsonify({"image": get_signature(username)})
        image = str((request.get_json(silent=True) or {}).get("image") or "") if request.method == "PUT" else ""
        if request.method == "PUT" and not _valid(image):
            return jsonify({"error": "簽名格式不正確或太大，請重新簽一次。"}), 400
        ensure_schema()
        with common_db.transaction() as (conn, kind):
            ph = common_db.placeholder(kind)
            conn.execute(f"DELETE FROM user_signatures WHERE username={ph}", (username,))
            if image:
                conn.execute(f"INSERT INTO user_signatures (username, image, updated_at) VALUES ({ph},{ph},{ph})",
                             (username, image, dt.datetime.now(dt.timezone.utc).isoformat()))
        return jsonify({"ok": True})

    app.add_url_rule("/api/account/signature", view_func=view, endpoint="account_signature", methods=["GET", "PUT", "DELETE"])
    return app
