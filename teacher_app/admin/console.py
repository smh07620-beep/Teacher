"""新系統管理頁（2026-12 改版）的後端：人員、系統狀態。

GET    /api/admin/people                         人員清單（含 PGY 學員勾選）
GET    /api/users/<username>/records-summary     這個帳號有沒有學習／考試／評核紀錄
DELETE /api/users/<username>                     刪除：只限完全沒有紀錄的帳號（有紀錄只能停用）
GET    /api/admin/console/status                 系統狀態：一句話總結＋各卡片
POST   /api/admin/console/test-email             寄一封測試信給自己

帳號寫入沿用 /api/users（POST、PATCH）與 /api/users/<u>/training-audience；
/api/users 的寫入受敏感操作驗證（elevation）保護。
"""
from __future__ import annotations

import datetime as dt
import os
from typing import Any

from flask import jsonify

from teacher_app.common import db as common_db
from teacher_app.common.auth import has_permission

# (資料表, 欄位, 用 username 或 emp_id 比對)
RECORD_SOURCES = (
    ("exam_records", "emp_id", "emp"),
    ("exam_attempts", "username", "user"),
    ("learning_progress", "username", "user"),
    ("material_progress", "emp_id", "emp"),
    ("slide_checkpoint_answers", "username", "user"),
    ("course_completion_certificates", "username", "user"),
    ("pgy_assessments", "emp_id", "emp"),
    ("pgy_assignments", "learner_username", "user"),
    ("pgy_assignments", "teacher_username", "user"),
    ("pgy_course_records", "learner_username", "user"),
    ("pgy_course_records", "teacher_username", "user"),
    ("training_interventions", "username", "user"),
)
LABELS = {
    "exam_records": "考試成績", "exam_attempts": "考試作答", "learning_progress": "學習進度", "material_progress": "教材閱讀",
    "slide_checkpoint_answers": "教材小測驗", "course_completion_certificates": "完訓證明", "pgy_assessments": "PGY 評核",
    "pgy_assignments": "PGY 評核流程", "pgy_course_records": "討論紀錄／實作評核", "training_interventions": "補強紀錄",
}


def _current():
    from flask import current_app

    from teacher_app.learning.routes import _user

    user, denied = _user(current_app)
    return None if denied else user


def _count(table: str, column: str, value: str) -> int:
    if not value:
        return 0
    try:
        with common_db.read_connection() as (conn, kind):
            ph = common_db.placeholder(kind)
            row = common_db.fetch_one(conn, f"SELECT COUNT(*) AS n FROM {table} WHERE {column}={ph}", (value,))
            return int((row or {}).get("n") or 0)
    except Exception:
        return 0  # 資料表在這個部署還不存在


def records_summary(username: str, emp_id: str) -> dict:
    counts: dict[str, int] = {}
    for table, column, by in RECORD_SOURCES:
        n = _count(table, column, username if by == "user" else emp_id)
        if n:
            label = LABELS.get(table, table)
            counts[label] = counts.get(label, 0) + n
    return {"hasRecords": bool(counts), "counts": counts}


def _pgy_flags() -> dict[str, bool]:
    try:
        with common_db.read_connection() as (conn, _kind):
            rows = common_db.fetch_all(conn, "SELECT username, pgy_learner FROM user_accounts")
        return {str(r.get("username")): str(r.get("pgy_learner")).lower() in {"1", "true", "t", "yes"} for r in rows}
    except Exception:
        return {}


def storage_counts() -> dict[str, int]:
    try:
        with common_db.read_connection() as (conn, _kind):
            rows = common_db.fetch_all(conn, "SELECT storage_backend AS b, COUNT(*) AS n FROM materials GROUP BY storage_backend")
        return {str(r.get("b") or "local"): int(r.get("n") or 0) for r in rows}
    except Exception:
        return {}


def _storage_light() -> dict:
    names = {"r2": "R2", "mega": "MEGA", "gdrive": "Google Drive", "oci": "Oracle 雲端", "local": "主機本地"}
    counts = storage_counts()
    text = "、".join(f"{names.get(k, k)} {n} 份" for k, n in sorted(counts.items(), key=lambda kv: -kv[1])) or "沒有教材"
    legacy = sum(n for k, n in counts.items() if k in ("gdrive", "oci"))
    detail = f"教材存放位置：{text}。" + ("仍有教材放在 Google Drive／Oracle 雲端，搬到 R2 前不能停用這兩種。" if legacy else "")
    return {"key": "storage", "label": "教材存放位置", "state": "ok", "detail": detail}


def _old_pgy_light() -> dict:
    """舊版評核還有沒有資料：0 筆才可以把舊程式整支移除。"""
    counts = {}
    for table, label in (("pgy_assignments", "舊簽核流程"), ("pgy_assessments", "舊評核表")):
        try:
            with common_db.read_connection() as (conn, _kind):
                counts[label] = int((common_db.fetch_one(conn, f"SELECT COUNT(*) AS n FROM {table}") or {}).get("n") or 0)
        except Exception:
            counts[label] = 0
    text = "、".join(f"{label} {n} 筆" for label, n in counts.items())
    note = "舊紀錄會保留，仍可查閱與輸出。" if any(counts.values()) else "沒有舊資料，舊版程式可以移除。"
    return {"key": "old-pgy", "label": "舊版 PGY 評核", "state": "ok", "detail": f"{text}。{note}"}


def status() -> dict:
    from teacher_app.admin import health_overview
    from teacher_app.maintenance import health as maintenance_health

    overview = health_overview.collect(health_state=lambda: maintenance_health.health_state(None))
    smtp_ready = bool(str(os.getenv("SMTP_HOST", "")).strip() and str(os.getenv("SMTP_FROM", "")).strip())
    lights = list(overview.get("lights") or [])
    lights.append({"key": "email", "label": "寄信", "state": "ok" if smtp_ready else "warn",
                   "detail": "已設定寄信伺服器，可按「寄測試信給我」確認。" if smtp_ready else "尚未設定 SMTP_HOST／SMTP_FROM，忘記密碼與提醒信無法寄出。"})
    from teacher_app.maintenance import mega_backup

    run = mega_backup.last_run()
    if run is None:
        mega_state, mega_detail = "warn", "還沒有每日 MEGA 備份紀錄。請在 GitHub 設定 MEGA_EMAIL／MEGA_PASSWORD，排程每天自動執行。"
    else:
        when = str(run["finishedAt"])[:16].replace("T", " ")
        if run["ok"]:
            mega_state, mega_detail = "ok", f"上次備份 {when}（UTC）：資料庫 {run['dbFile']}，教材累計 {run['materialsBackedUp']} 份。只當備份，學員一律從 R2 讀教材。"
        else:
            mega_state, mega_detail = "warn", f"上次備份 {when}（UTC）沒有完成：{run['error']}"
        try:
            age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(str(run["finishedAt"]))
            if age > dt.timedelta(hours=48):
                mega_state, mega_detail = "warn", f"已超過 2 天沒有成功備份（上次 {when} UTC）。"
        except ValueError:
            pass
    lights.append({"key": "mega", "label": "MEGA 備份", "state": mega_state, "detail": mega_detail})
    lights.append(_storage_light())
    lights.append(_old_pgy_light())
    worst = "bad" if any(l.get("state") == "bad" for l in lights) else ("warn" if any(l.get("state") == "warn" for l in lights) else "ok")
    summary = {"ok": "一切正常。", "warn": "有項目需要留意，請看下方黃色卡片的說明。", "bad": "有服務異常，請先處理紅色卡片。"}[worst]
    return {"overall": worst, "summary": summary, "lights": lights, "checkedAt": overview.get("checkedAt"), "smtpReady": smtp_ready}


def register_admin_console(app):
    from teacher_app.auth import accounts
    from teacher_app.auth import repository as auth_repository
    from teacher_app.common import audit

    def deny(user, permission):
        if not user:
            return jsonify({"error": "請先登入。"}), 401
        if not has_permission(user, permission):
            return jsonify({"error": "權限不足。"}), 403
        return None

    def people():
        user = _current()
        denied = deny(user, "user.manage")
        if denied:
            return denied
        flags = _pgy_flags()
        rows = []
        for account in accounts.list_accounts():
            account.pop("permissions", None)
            account["pgyLearner"] = flags.get(account.get("username"), False)
            rows.append(account)
        from teacher_app.learning.page_routes import GROUP_LABELS

        return jsonify({"people": rows, "groups": [{"id": k, "label": v} for k, v in GROUP_LABELS.items()], "me": user.get("username")})

    def summary(username):
        user = _current()
        denied = deny(user, "user.manage")
        if denied:
            return denied
        row = auth_repository.find_user(username)
        if not row:
            return jsonify({"error": "找不到帳號。"}), 404
        return jsonify(records_summary(str(row.get("username") or username), str(row.get("emp_id") or "")))

    def remove(username):
        user = _current()
        denied = deny(user, "user.manage")
        if denied:
            return denied
        row = auth_repository.find_user(username)
        if not row:
            return jsonify({"error": "找不到帳號。"}), 404
        key = str(row.get("username") or username)
        if key == user.get("username"):
            return jsonify({"error": "不能刪除自己的帳號。"}), 400
        found = records_summary(key, str(row.get("emp_id") or ""))
        if found["hasRecords"]:
            return jsonify({"error": "這個帳號已有紀錄，只能停用（保留紀錄、可恢復、仍可輸出）。", **found}), 409
        with common_db.transaction() as (conn, kind):
            ph = common_db.placeholder(kind)
            conn.execute(f"DELETE FROM user_accounts WHERE username={ph}", (key,))
        audit.record_event(actor=user, action="account.delete", target_type="account", target_id=key,
                           group=str(row.get("preferred_group") or ""),
                           before={"username": key, "name": row.get("display_name") or "", "empId": row.get("emp_id") or ""})
        return jsonify({"ok": True})

    def console_status():
        user = _current()
        denied = deny(user, "system.manage")
        if denied:
            return denied
        return jsonify(status())

    def test_email():
        user = _current()
        denied = deny(user, "system.manage")
        if denied:
            return denied
        from teacher_app.auth import self_service

        row = auth_repository.find_user(user.get("username")) or {}
        to = str(row.get("email") or "").strip()
        if not to:
            return jsonify({"error": "你的帳號還沒有 Email，請先到「帳號設定」填寫。"}), 400
        try:
            sent = self_service._send(to, "【醫學檢驗教學平台】測試信", "這是一封測試信。收到代表網站可以正常寄出提醒與忘記密碼信。")
        except Exception as exc:  # noqa: BLE001 - shown to the admin in plain words
            return jsonify({"error": f"寄送失敗：{str(exc)[:160]}"}), 502
        if not sent:
            return jsonify({"error": "尚未設定寄信伺服器（SMTP_HOST／SMTP_FROM）。"}), 400
        return jsonify({"ok": True, "to": to})

    app.add_url_rule("/api/admin/people", view_func=people, endpoint="admin_console_people", methods=["GET"])
    app.add_url_rule("/api/users/<username>/records-summary", view_func=summary, endpoint="admin_console_records_summary", methods=["GET"])
    app.add_url_rule("/api/users/<username>", view_func=remove, endpoint="admin_console_delete_user", methods=["DELETE"])
    app.add_url_rule("/api/admin/console/status", view_func=console_status, endpoint="admin_console_status", methods=["GET"])
    app.add_url_rule("/api/admin/console/test-email", view_func=test_email, endpoint="admin_console_test_email", methods=["POST"])
    return app
