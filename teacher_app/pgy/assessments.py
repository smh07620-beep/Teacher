"""Word templates for PGY evaluation forms (討論紀錄、DOPS、mini-CEX)."""
from __future__ import annotations

import datetime as dt

from teacher_app.common import db as common_db


# 和課程步驟（course_steps.STEP_KINDS）一致：上傳後，匯出評核表就套用該範本。
PGY_ASSESSMENT_TYPES = {
    "discussion": "PGY 學員教學與討論紀錄表",
    "dops": "DOPS 直接觀察操作技能評量",
    "mini_cex": "MINI-CEX 臨床能力評估",
    "ipe": "跨領域團隊合作照護訓練紀錄（IPE）",
}


def init_schema(connection_factory=None) -> None:
    if connection_factory is None:
        scope_cm = common_db.transaction()
        with scope_cm as (conn, kind):
            _create_schema(conn, kind)
        return
    conn, kind = connection_factory()
    try:
        _create_schema(conn, kind)
    finally:
        conn.close()


def _create_schema(conn, kind: str) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pgy_assessment_templates (
            template_type TEXT PRIMARY KEY, filename TEXT NOT NULL, uploaded_at TEXT NOT NULL,
            storage_backend TEXT NOT NULL DEFAULT 'local', storage_key TEXT NOT NULL DEFAULT '',
            source_url TEXT NOT NULL DEFAULT ''
        )
    """)


def template_to_dict(row) -> dict:
    data = dict(row)
    template_type = data.get("template_type", "")
    return {
        "templateType": template_type,
        "label": PGY_ASSESSMENT_TYPES.get(template_type, template_type),
        "filename": data.get("filename", ""),
        "uploadedAt": data.get("uploaded_at", ""),
        "storageBackend": data.get("storage_backend", "local"),
        "sourceUrl": data.get("source_url", ""),
        "exists": True,
    }


def list_templates() -> list[dict]:
    with common_db.read_connection() as (conn, _kind):
        rows = conn.execute("SELECT * FROM pgy_assessment_templates ORDER BY template_type").fetchall()
    return [template_to_dict(row) for row in rows]


def get_template(template_type: str) -> dict | None:
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        row = conn.execute(
            f"SELECT * FROM pgy_assessment_templates WHERE template_type={ph}",
            (template_type,),
        ).fetchone()
    return dict(row) if row else None


def save_template(template_type: str, filename: str, backend: str, key: str, source_url: str = "") -> None:
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    with common_db.transaction() as (conn, kind):
        values = (template_type, filename, now, backend, key, source_url)
        if kind == "postgres":
            conn.execute("""INSERT INTO pgy_assessment_templates(template_type,filename,uploaded_at,storage_backend,storage_key,source_url)
                VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(template_type) DO UPDATE SET
                filename=EXCLUDED.filename,uploaded_at=EXCLUDED.uploaded_at,storage_backend=EXCLUDED.storage_backend,
                storage_key=EXCLUDED.storage_key,source_url=EXCLUDED.source_url""", values)
        else:
            conn.execute("""INSERT INTO pgy_assessment_templates(template_type,filename,uploaded_at,storage_backend,storage_key,source_url)
                VALUES(?,?,?,?,?,?) ON CONFLICT(template_type) DO UPDATE SET
                filename=excluded.filename,uploaded_at=excluded.uploaded_at,storage_backend=excluded.storage_backend,
                storage_key=excluded.storage_key,source_url=excluded.source_url""", values)


def delete_template(template_type: str) -> None:
    with common_db.transaction() as (conn, kind):
        conn.execute(
            f"DELETE FROM pgy_assessment_templates WHERE template_type={common_db.placeholder(kind)}",
            (template_type,),
        )


__all__ = [
    "PGY_ASSESSMENT_TYPES", "delete_template", "get_template", "init_schema",
    "list_templates", "save_template", "template_to_dict",
]
