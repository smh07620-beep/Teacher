"""Canonical logical backup/restore implementation.

HTTP/auth/elevation compatibility remains in root ``backup_restore.py`` while
archive validation and persistence ownership live here.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import io
import json
import logging
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable

from teacher_app.common import db as common_db
from teacher_app.common.auth import normalize_roles

LOGGER = logging.getLogger(__name__)

BACKUP_FORMAT = "teacher-backup-v1"
DEFAULT_TABLES = (
    "user_accounts", "courses", "quiz_categories", "quiz_questions",
    "exam_records", "materials", "pgy_assignments", "pgy_assignment_audit",
    "exam_attempts", "schema_migrations", "learning_progress",
    "material_text_index", "media_processing_jobs", "atlas_import_previews",
    "audit_events", "external_media", "question_versions",
    "question_attempt_analytics", "media_script_jobs", "media_scripts",
    "media_audio_jobs", "media_subtitle_jobs", "media_subtitles",
    "ai_presentation_templates", "ai_presentation_jobs", "ai_presentations", "ai_presentation_publications",
    "ai_video_jobs", "ai_presentation_videos", "ai_video_publications",
    "learning_assignments", "material_progress", "material_versions",
    "training_interventions", "material_derivative_publications",
    "email_delivery_attempts", "email_reminder_runs", "notification_state", "notification_preferences",
    "material_jobs", "material_upload_sessions", "worker_heartbeats", "material_publish_receipts",
    "r2_usage_ledger", "operational_incidents", "operational_incident_responses",
    "operational_metric_samples", "forecast_predictions",
    # 2026-12-22：訓練與評核佐證——漏備份就無法在評鑑時舉證。
    "pgy_course_records", "pgy_record_photos", "pgy_discussion_drafts", "pgy_training_plans", "user_signatures",
    "pgy_assessments", "pgy_assessment_templates", "doc_templates",
    "course_completion_certificates", "course_feedback",
    # 考試設定與隨堂小題
    "exam_assignees", "exam_windows", "exam_blueprints", "exam_blueprint_snapshots", "quiz_publications",
    "slide_checkpoints", "slide_checkpoint_answers", "learning_reminders",
    # 內容與個人設定
    "atlas_items", "announcements", "saved_learning_items",
    "notification_read_state", "notification_email_preferences", "email_notification_log",
)
# 刻意不備份的資料表：短效權杖、執行中的工作狀態、流量與監控數字、備份自己的紀錄。
# tests/test_backup_coverage_20261222.py 會檢查：新資料表一定要放進上面或這裡其中一份清單。
EXCLUDED_TABLES = frozenset({
    "admin_elevations", "password_reset_tokens", "app_meta",
    "ai_question_jobs", "course_bundle_followups", "course_bundle_requests",
    "material_motion_layouts", "material_search_status", "material_worker_heartbeats",
    "mega_backup_files", "mega_backup_runs",
    "operational_forecast_predictions", "operational_incident_events", "operational_metric_snapshots",
    "r2_upload_reservations", "traffic_alerts", "traffic_usage",
})


def utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def app_version() -> str:
    try:
        value = Path(__file__).resolve().parents[2].joinpath("VERSION").read_text(encoding="utf-8").strip()
        return value or "unknown"
    except Exception:
        return "unknown"


@contextmanager
def _read_scope(connection_factory: Callable | None = None):
    if connection_factory is None:
        with common_db.read_connection() as pair:
            yield pair
        return
    conn, kind = connection_factory()
    try:
        yield conn, kind
    finally:
        conn.close()


@contextmanager
def _write_scope(connection_factory: Callable | None = None):
    if connection_factory is None:
        with common_db.transaction() as pair:
            yield pair
        return
    conn, kind = connection_factory()
    try:
        if kind == "postgres" and hasattr(conn, "transaction"):
            with conn.transaction():
                yield conn, kind
        else:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn, kind
            except Exception:
                conn.rollback()
                raise
            else:
                conn.commit()
    finally:
        conn.close()


def _existing_tables(conn, kind: str) -> set[str]:
    if kind == "postgres":
        rows = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall()
        return {str(dict(row).get("tablename", "")) for row in rows}
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {str(dict(row).get("name", "")) for row in rows}


def _table_rows(conn, table: str) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(f'SELECT * FROM "{table}"').fetchall()]


def _table_columns(conn, kind: str, table: str) -> set[str]:
    if kind == "postgres":
        rows = conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = %s",
            (table,),
        ).fetchall()
        return {str(dict(row).get("column_name", "")) for row in rows}
    rows = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
    return {str(row[1]) for row in rows}


def _restore_value(kind: str, value: Any) -> Any:
    """JSONB columns come back from a backup as dict/list; bind them as JSON."""
    if not isinstance(value, (dict, list)):
        return value
    if kind == "postgres":
        from psycopg.types.json import Json

        return Json(value)
    return json.dumps(value, ensure_ascii=False)


@contextmanager
def _row_scope(conn, kind: str):
    """One bad row must not abort the whole PostgreSQL transaction (savepoint)."""
    if kind == "postgres" and hasattr(conn, "transaction"):
        with conn.transaction():
            yield
        return
    yield


def compatible_restore_row(table: str, row: dict[str, Any], destination_columns: set[str]) -> dict[str, Any]:
    compatible = {column: value for column, value in row.items() if column in destination_columns}
    if table == "user_accounts" and "roles_json" in destination_columns and "roles_json" not in compatible:
        compatible["roles_json"] = json.dumps(
            normalize_roles(None, primary=row.get("role")),
            ensure_ascii=False,
            separators=(",", ":"),
        )
    return compatible


def build_backup(connection_factory: Callable | None = None) -> dict[str, Any]:
    with _read_scope(connection_factory) as (conn, kind):
        existing = _existing_tables(conn, kind)
        tables = {name: _table_rows(conn, name) for name in DEFAULT_TABLES if name in existing}
    payload = {
        "format": BACKUP_FORMAT,
        "createdAt": utcnow(),
        "version": app_version(),
        "tables": tables,
    }
    body = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    payload["sha256"] = hashlib.sha256(body).hexdigest()
    return payload


def zip_payload(payload: dict[str, Any]) -> bytes:
    raw = json.dumps(payload, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("teacher-backup.json", raw)
    return buf.getvalue()


def parse_backup_zip(raw: bytes, *, max_expanded_mb: int = 500) -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        if names != ["teacher-backup.json"]:
            raise ValueError("備份 ZIP 結構不正確。")
        info = archive.getinfo(names[0])
        max_expanded = max(1, min(2048, int(max_expanded_mb))) * 1024 * 1024
        if info.file_size > max_expanded:
            raise ValueError("備份解壓後大小超過限制。")
        payload = json.loads(archive.read(names[0]).decode("utf-8"))

    if payload.get("format") != BACKUP_FORMAT or not isinstance(payload.get("tables"), dict):
        raise ValueError("不是 Teacher 備份格式。")
    stored_sha = str(payload.get("sha256") or "").strip().lower()
    unsigned = dict(payload)
    unsigned.pop("sha256", None)
    expected_sha = hashlib.sha256(
        json.dumps(unsigned, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    if not stored_sha or not hmac.compare_digest(stored_sha, expected_sha):
        raise ValueError("備份 SHA256 驗證失敗。")
    return payload


def restore_rehearsal(
    payload: dict[str, Any],
    connection_factory: Callable | None = None,
) -> dict[str, Any]:
    """Validate one backup against the current schema without writing any rows."""
    tables = payload.get("tables") if isinstance(payload, dict) else None
    if payload.get("format") != BACKUP_FORMAT or not isinstance(tables, dict):
        raise ValueError("不是 Teacher 備份格式。")

    report: dict[str, Any] = {
        "format": payload.get("format"),
        "backupCreatedAt": str(payload.get("createdAt") or ""),
        "backupVersion": str(payload.get("version") or ""),
        "safeToAttemptRestore": True,
        "tables": {},
        "totals": {
            "sourceRows": 0,
            "compatibleRows": 0,
            "skippedRows": 0,
            "missingTables": 0,
        },
    }
    with _read_scope(connection_factory) as (conn, kind):
        existing = _existing_tables(conn, kind)
        for table, rows in tables.items():
            if table not in DEFAULT_TABLES or not isinstance(rows, list):
                continue
            source_rows = len(rows)
            report["totals"]["sourceRows"] += source_rows
            if table not in existing:
                report["tables"][table] = {
                    "exists": False,
                    "sourceRows": source_rows,
                    "compatibleRows": 0,
                    "skippedRows": source_rows,
                    "missingColumns": [],
                }
                report["totals"]["missingTables"] += 1
                report["totals"]["skippedRows"] += source_rows
                report["safeToAttemptRestore"] = False
                continue

            destination_columns = _table_columns(conn, kind, table)
            compatible_rows = 0
            skipped_rows = 0
            source_columns: set[str] = set()
            for row in rows:
                if not isinstance(row, dict) or not row:
                    skipped_rows += 1
                    continue
                source_columns.update(str(key) for key in row)
                compatible = compatible_restore_row(table, row, destination_columns)
                if compatible:
                    compatible_rows += 1
                else:
                    skipped_rows += 1
            missing_columns = sorted(source_columns - destination_columns)
            report["tables"][table] = {
                "exists": True,
                "sourceRows": source_rows,
                "compatibleRows": compatible_rows,
                "skippedRows": skipped_rows,
                "missingColumns": missing_columns,
            }
            report["totals"]["compatibleRows"] += compatible_rows
            report["totals"]["skippedRows"] += skipped_rows
            if source_rows and compatible_rows == 0:
                report["safeToAttemptRestore"] = False

    return report


def restore_backup(
    payload: dict[str, Any],
    connection_factory: Callable | None = None,
    *,
    failures: dict[str, int] | None = None,
) -> dict[str, int]:
    """Insert missing rows only. ``failures`` (optional) collects rows that could not be written."""
    restored: dict[str, int] = {}
    with _write_scope(connection_factory) as (conn, kind):
        ph = common_db.placeholder(kind)
        existing = _existing_tables(conn, kind)
        for table, rows in payload.get("tables", {}).items():
            if table not in DEFAULT_TABLES or table not in existing or not isinstance(rows, list):
                continue
            destination_columns = _table_columns(conn, kind, table)
            count = 0
            failed = 0
            for row in rows:
                if not isinstance(row, dict) or not row:
                    continue
                compatible = compatible_restore_row(table, row, destination_columns)
                if not compatible:
                    continue
                cols = list(compatible)
                placeholders = ",".join([ph] * len(cols))
                col_sql = ",".join(f'"{column}"' for column in cols)
                values = tuple(_restore_value(kind, compatible[column]) for column in cols)
                insert = (
                    f'INSERT INTO "{table}" ({col_sql}) VALUES ({placeholders}) ON CONFLICT DO NOTHING'
                    if kind == "postgres"
                    else f'INSERT OR IGNORE INTO "{table}" ({col_sql}) VALUES ({placeholders})'
                )
                try:
                    with _row_scope(conn, kind):
                        result = conn.execute(insert, values)
                    count += max(0, int(result.rowcount or 0))
                except Exception as exc:
                    # Restore stays conservative: incompatible individual rows are skipped.
                    failed += 1
                    LOGGER.warning("backup restore skipped one row table=%s error_type=%s", table, type(exc).__name__)
            if failed and failures is not None:
                failures[table] = failed
            restored[table] = count
    return restored
