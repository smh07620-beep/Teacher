"""老師從學員進度頁按「提醒」（2026-12-22）。

提醒誰由伺服器依目前進度決定：卡在老師評核 → 提醒該組臨床教師／組長；其他 → 提醒學員。
對方的待辦會標示「老師提醒」，有填 Email 且開啟通知的人另外收到信。
同一位學員同一門課、同一個對象一天只能提醒一次，避免洗版。

資料表 learning_reminders(id, course_id, learner_username, target, sent_by, sent_by_name, sent_at, emailed)
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import uuid
from typing import Any, Mapping

from teacher_app.common import audit
from teacher_app.common import db as common_db
from teacher_app.common import scope
from teacher_app.common.auth import has_permission, has_role

LOGGER = logging.getLogger(__name__)
SHOW_DAYS = 7
_ready: set[str] = set()


def _key() -> str:
    return os.environ.get("DATABASE_URL") or os.environ.get("TEACHER_SQLITE_PATH") or "default"


def ensure_schema() -> None:
    if _key() in _ready:
        return
    with common_db.transaction() as (conn, _kind):
        conn.execute("""CREATE TABLE IF NOT EXISTS learning_reminders (
            id TEXT PRIMARY KEY, course_id TEXT NOT NULL, learner_username TEXT NOT NULL,
            target TEXT NOT NULL, sent_by TEXT NOT NULL, sent_by_name TEXT NOT NULL DEFAULT '',
            sent_at TEXT NOT NULL, emailed INTEGER NOT NULL DEFAULT 0)""")
    _ready.add(_key())


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def last_sent(course_ids: list[str]) -> dict[tuple[str, str], str]:
    if not course_ids:
        return {}
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        marks = ",".join([common_db.placeholder(kind)] * len(course_ids))
        rows = common_db.fetch_all(
            conn,
            f"SELECT course_id, learner_username, MAX(sent_at) AS sent_at FROM learning_reminders "
            f"WHERE course_id IN ({marks}) GROUP BY course_id, learner_username",
            tuple(course_ids),
        )
    return {(r["course_id"], r["learner_username"]): r["sent_at"] for r in rows}


def recent_for_learner(username: str) -> dict[str, str]:
    """course id -> name of the teacher who sent a reminder in the last few days."""
    return _recent("learner", username)


def recent_for_evaluators() -> set[tuple[str, str]]:
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        rows = common_db.fetch_all(
            conn, f"SELECT course_id, learner_username FROM learning_reminders WHERE target='teacher' AND sent_at>={ph}",
            ((_now() - dt.timedelta(days=SHOW_DAYS)).isoformat(),))
    return {(r["course_id"], r["learner_username"]) for r in rows}


def _recent(target: str, username: str) -> dict[str, str]:
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        rows = common_db.fetch_all(
            conn,
            f"SELECT course_id, sent_by_name FROM learning_reminders WHERE target={ph} AND learner_username={ph} "
            f"AND sent_at>={ph} ORDER BY sent_at",
            (target, username, (_now() - dt.timedelta(days=SHOW_DAYS)).isoformat()),
        )
    return {r["course_id"]: r["sent_by_name"] or "老師" for r in rows}


def _evaluators(course_group: str, learner: str) -> list[dict]:
    from teacher_app.pgy.course_steps import TEACHER_ROLES, active_accounts

    group = scope.normalize_group(course_group)
    return [
        user for user in active_accounts()
        if any(has_role(user, role) for role in TEACHER_ROLES)
        and scope.normalize_group(user.get("preferredGroup")) == group
        and user.get("username") != learner
    ]


def _email(username: str, subject: str, body: str) -> bool:
    from teacher_app.auth import repository as auth_repository
    from teacher_app.auth.self_service import _send

    row = auth_repository.find_user(username) or {}
    if not row.get("email") or not row.get("email_notifications", True):
        return False
    try:
        return bool(_send(row["email"], subject, body))
    except Exception as exc:
        LOGGER.warning("progress reminder email failed error_type=%s", type(exc).__name__)
        return False


def may_remind(user: Mapping[str, Any]) -> bool:
    """Teachers of the group, leaders and managers; auditors are read-only."""
    return has_permission(user, "learning.assign") or has_permission(user, "evaluation.review")


def remind(user: Mapping[str, Any], course_id: str, username: str) -> dict:
    from teacher_app.courses import repository as course_repository
    from teacher_app.learning import progress_grid
    from teacher_app.pgy.course_steps import active_accounts

    if not may_remind(user):
        raise progress_grid.GridError("權限不足：只有老師、組長與管理者可以提醒。", 403)
    course = course_repository.get_course(course_id)
    if not course:
        raise progress_grid.GridError("找不到這門課。", 404)
    progress_grid.allowed_group(user, str(course.get("group") or ""))
    learner = next((a for a in active_accounts() if a.get("username") == username), None)
    cell = progress_grid._cell(learner, course) if learner else None
    if not cell:
        raise progress_grid.GridError("這門課沒有指派給這位學員。", 404)
    if cell["status"] == "done":
        raise progress_grid.GridError("這門課已經完成，不用提醒。", 409)
    # 未達標也是等老師安排重評；只有評核步驟卡住時才提醒老師。
    target = "teacher" if cell["stuckKind"] in ("discussion", "dops", "mini_cex") and cell["stuckWaiting"] else "learner"

    ensure_schema()
    since = (_now() - dt.timedelta(hours=20)).isoformat()
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        recent = common_db.fetch_one(
            conn,
            f"SELECT id FROM learning_reminders WHERE course_id={ph} AND learner_username={ph} AND target={ph} AND sent_at>={ph}",
            (course_id, username, target, since),
        )
    if recent:
        raise progress_grid.GridError("今天已經提醒過了，明天再提醒。", 409)

    title = str(course.get("title") or "課程")
    learner_name = str(learner.get("name") or username)
    sender = str(user.get("name") or user.get("username") or "老師")
    if target == "teacher":
        people = _evaluators(str(course.get("group") or ""), username)
        if not people:
            raise progress_grid.GridError("這個組別還沒有臨床教師或組長可以評核。", 409)
        subject = "醫學檢驗教學平台｜有學員等你評核"
        text = f"{learner_name} 的「{title}」正在等「{cell['stuckAt']}」。\n請登入教學平台，從右下角「教師工具 → 評核簽章」處理。"
    else:
        people = [learner]
        subject = "醫學檢驗教學平台｜老師提醒你完成課程"
        text = f"{sender} 提醒你完成「{title}」，目前停在「{cell['stuckAt']}」。\n請登入教學平台，首頁的待辦可以直接進入。"
    # 先記錄再寄信：寄信較慢，連按兩次也只會寄一次。
    reminder_id = uuid.uuid4().hex
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute(
            f"INSERT INTO learning_reminders(id,course_id,learner_username,target,sent_by,sent_by_name,sent_at) "
            f"VALUES({','.join([ph] * 7)})",
            (reminder_id, course_id, username, target, str(user.get("username") or ""), sender, _now().isoformat()),
        )
    emailed = sum(_email(str(p.get("username") or ""), subject, f"您好 {p.get('name') or ''}：\n\n{text}") for p in people)
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute(f"UPDATE learning_reminders SET emailed={ph} WHERE id={ph}", (emailed, reminder_id))
    audit.record_event(actor=user, action="learning.reminder.send", target_type="course", target_id=course_id,
                       group=str(course.get("group") or ""), after={"learner": username, "target": target, "emailed": emailed})
    who = "評核老師" if target == "teacher" else learner_name
    return {"ok": True, "target": target, "emailed": emailed,
            "message": f"已提醒{who}，對方的待辦會標示。" + (f"Email 寄出 {emailed} 封。" if emailed else "對方沒有可用的 Email，所以沒有寄信。")}
