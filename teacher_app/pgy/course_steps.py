"""PGY 課程頁的考試後步驟（2026-12 改版）。

順序：讀教材 → 考試 → ③ 討論紀錄（學員寫、臨床教師回饋與給分）
→ ④ 實作評核（DOPS／mini-CEX，臨床教師逐項 1～5 分）→ ⑤ 學員「我已閱讀，確認」。

* 80 分及格（評核以平均分 / 5 × 100 換算）。
* 未達標：臨床教師按「安排重評」→ 產生新一次紀錄；舊紀錄保留（superseded）並一起輸出。
* 品管醫檢師、主任、副主任不在網站上簽，這裡不做他們的步驟。

API
  POST /api/pgy/course/<course_id>/discussion        學員送出討論內容與心得
  GET  /api/pgy/course-records/pending                臨床教師待評核清單
  POST /api/pgy/course-records/<id>/evaluate          臨床教師評核（討論：score；實作：ratings）
  POST /api/pgy/course-records/<id>/confirm           學員確認（學員簽章）
  POST /api/pgy/course-records/<id>/reassess          臨床教師安排重評
"""
from __future__ import annotations

import datetime as dt
import json
import uuid
from typing import Any, Mapping

from flask import jsonify, request

from teacher_app.common import db as common_db
from teacher_app.common import scope
from teacher_app.common.auth import has_role

PASSING_SCORE = 80
STEP_KINDS = ("discussion", "dops", "mini_cex")
STEP_LABELS = {"discussion": "討論紀錄", "dops": "實作評核（DOPS）", "mini_cex": "實作評核（mini-CEX）"}
RATING_ITEMS = {
    "discussion": [],
    "dops": ["操作前準備與身分確認", "技術步驟與熟練度", "安全與感染管制", "檢體／設備品質管理", "溝通與專業態度", "整體操作能力"],
    "mini_cex": ["臨床任務與準備", "專業知識與判斷", "溝通與說明", "病人安全與專業態度", "整體臨床能力"],
}
RATING_HINTS = {1: "明顯不足，需重新學習", 2: "需要大量協助", 3: "需要部分提醒", 4: "可獨立完成", 5: "熟練，可指導他人"}
# 教學管理者與系統管理者不能代替臨床教師評核（AGENTS.md）。
TEACHER_ROLES = ("clinical_teacher", "group_leader")

_ready: set[str] = set()


def _db_key() -> str:
    import os

    return os.environ.get("DATABASE_URL") or os.environ.get("TEACHER_SQLITE_PATH") or "default"


class StepError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def ensure_schema() -> None:
    if _db_key() in _ready:
        return
    with common_db.transaction() as (conn, _kind):
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pgy_course_records (
                id TEXT PRIMARY KEY, course_id TEXT NOT NULL, learner_username TEXT NOT NULL,
                kind TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'waiting_teacher',
                learner_text TEXT NOT NULL DEFAULT '', teacher_feedback TEXT NOT NULL DEFAULT '',
                ratings TEXT NOT NULL DEFAULT '[]', score REAL NOT NULL DEFAULT 0,
                passed INTEGER NOT NULL DEFAULT 0, superseded INTEGER NOT NULL DEFAULT 0,
                teacher_username TEXT NOT NULL DEFAULT '', teacher_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL, evaluated_at TEXT NOT NULL DEFAULT '',
                confirmed_at TEXT NOT NULL DEFAULT ''
            )
        """)
    _ready.add(_db_key())


def _row(record: Mapping[str, Any] | None) -> dict | None:
    if not record:
        return None
    data = dict(record)
    try:
        ratings = json.loads(data.get("ratings") or "[]")
    except (TypeError, ValueError):
        ratings = []
    return {
        "id": data["id"],
        "courseId": data["course_id"],
        "learner": data["learner_username"],
        "kind": data["kind"],
        "label": STEP_LABELS.get(data["kind"], data["kind"]),
        "attempt": int(data.get("attempt") or 1),
        "status": data.get("status") or "",
        "learnerText": data.get("learner_text") or "",
        "teacherFeedback": data.get("teacher_feedback") or "",
        "ratings": ratings if isinstance(ratings, list) else [],
        "score": round(float(data.get("score") or 0)),
        "passed": bool(data.get("passed")),
        "superseded": bool(data.get("superseded")),
        "teacherName": data.get("teacher_name") or "",
        "createdAt": data.get("created_at") or "",
        "evaluatedAt": data.get("evaluated_at") or "",
        "confirmedAt": data.get("confirmed_at") or "",
    }


def _username(user: Mapping[str, Any] | None) -> str:
    return str((user or {}).get("username") or "").strip()


def records_for(course_id: str, learner: str) -> list[dict]:
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        rows = common_db.fetch_all(
            conn,
            f"SELECT * FROM pgy_course_records WHERE course_id={ph} AND learner_username={ph} ORDER BY created_at",
            (course_id, learner),
        )
    return [_row(r) for r in rows]


def _get(record_id: str) -> dict | None:
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        return _row(common_db.fetch_one(conn, f"SELECT * FROM pgy_course_records WHERE id={ph}", (record_id,)))


def _insert(conn, kind, *, course_id: str, learner: str, step: str, attempt: int, status: str, text: str = "") -> str:
    ph = common_db.placeholder(kind)
    record_id = uuid.uuid4().hex
    conn.execute(
        f"INSERT INTO pgy_course_records(id,course_id,learner_username,kind,attempt,status,learner_text,created_at)"
        f" VALUES({ph},{ph},{ph},{ph},{ph},{ph},{ph},{ph})",
        (record_id, course_id, learner, step, attempt, status, text, _now()),
    )
    return record_id


def current(records: list[dict], step: str) -> dict | None:
    live = [r for r in records if r["kind"] == step and not r["superseded"]]
    return live[-1] if live else None


def learner_steps(course: Mapping[str, Any], learner: str, *, exam_passed: bool) -> list[dict]:
    """Steps appended after the exam on the learner course page."""
    kinds = [k for k in STEP_KINDS if k in (course.get("pgySteps") or [])]
    if not kinds:
        return []
    records = records_for(str(course["id"]), learner)
    out = []
    earlier_done = exam_passed
    for step in kinds:
        record = current(records, step)
        history = [r for r in records if r["kind"] == step and r["superseded"]]
        state = {"kind": step, "title": STEP_LABELS[step], "record": record, "history": history}
        if not earlier_done:
            state.update(done=False, waiting=True, detail="前面的步驟完成後才會開始")
        elif record is None:
            if step == "discussion":
                state.update(done=False, action="write", detail="寫下這次的討論內容與心得，送給臨床教師回饋")
            else:
                # 考試通過後自動進入臨床教師的待評核清單。
                state.update(done=False, waiting=True, detail="等臨床教師實作評核")
        elif record["status"] == "waiting_teacher":
            state.update(done=False, waiting=True, detail="已送出，等臨床教師評核" if step == "discussion" else "等臨床教師實作評核")
        elif record["status"] == "needs_confirm":
            if record["passed"]:
                state.update(done=False, action="confirm", detail=f"{record['score']} 分・請確認評核結果")
            else:
                state.update(done=False, waiting=True, failed=True, detail=f"{record['score']} 分，未達 {PASSING_SCORE} 分・等臨床教師安排重評")
        elif record["status"] == "confirmed":
            state.update(done=bool(record["passed"]), detail=f"{record['score']} 分・已確認")
            if not record["passed"]:
                state.update(waiting=True, failed=True, detail=f"{record['score']} 分，未達 {PASSING_SCORE} 分・等臨床教師安排重評")
        else:
            state.update(done=False, waiting=True, detail="處理中")
        earlier_done = bool(state.get("done"))
        out.append(state)
    return out


def _audit(user, action: str, record_id: str, course: Mapping[str, Any], after: Mapping[str, Any]) -> None:
    try:
        from teacher_app.common import audit

        audit.record_event(actor=user, action=action, target_type="pgy_course_record", target_id=record_id,
                           group=str(course.get("group") or ""), after=dict(after))
    except Exception:
        pass


def _course(course_id: str) -> dict:
    from teacher_app.courses import repository as course_repository

    course = course_repository.get_course(course_id)
    if not course:
        raise StepError("找不到這門課。", 404)
    return course


def _is_teacher(user) -> bool:
    return any(has_role(user, role) for role in TEACHER_ROLES)


def _teacher_may(user, course: Mapping[str, Any]) -> bool:
    if not _is_teacher(user):
        return False
    own = scope.normalize_group((user or {}).get("preferredGroup") or (user or {}).get("preferred_group"))
    return own == scope.normalize_group(course.get("group"))


def _exam_passed(user_like: Mapping[str, Any], course_id: str) -> bool:
    from teacher_app.learning.page_routes import course_page

    data = course_page(user_like, course_id, include_pgy=False) or {}
    exams = [s for s in data.get("steps", []) if s.get("kind") == "exam"]
    materials = [s for s in data.get("steps", []) if s.get("kind") == "material"]
    return all(s.get("done") for s in materials) and all(s.get("done") for s in exams)


def submit_discussion(user, course_id: str, text: str) -> dict:
    course = _course(course_id)
    if "discussion" not in (course.get("pgySteps") or []):
        raise StepError("這門課沒有討論紀錄步驟。")
    text = str(text or "").strip()
    if len(text) < 10:
        raise StepError("請至少寫 10 個字的討論內容與心得。")
    learner = _username(user)
    if not _exam_passed(user, course_id):
        raise StepError("請先讀完教材並通過考試。")
    records = records_for(course_id, learner)
    record = current(records, "discussion")
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        if record and record["status"] == "waiting_teacher":
            conn.execute(f"UPDATE pgy_course_records SET learner_text={ph} WHERE id={ph}", (text[:8000], record["id"]))
            return {"ok": True, "id": record["id"]}
        if record:
            raise StepError("這次討論紀錄已評核，如需重寫請臨床教師安排重評。", 409)
        new_id = _insert(conn, kind, course_id=course_id, learner=learner, step="discussion", attempt=1, status="waiting_teacher", text=text[:8000])
    return {"ok": True, "id": new_id}


def _learner_account(username: str) -> dict:
    from teacher_app.auth import repository as auth_repository
    from teacher_app.auth import service as auth_service

    row = auth_repository.find_user(username)
    return auth_service.public_user(row, include_roles=True) if row else {"username": username, "name": username, "empId": ""}


def pending_for_teacher(user) -> list[dict]:
    """Discussion records waiting for feedback, plus learners whose exam passed
    and still need a DOPS / mini-CEX evaluation, plus failed ones to re-arrange."""
    if not _is_teacher(user):
        raise StepError("權限不足：此清單限臨床教師使用。", 403)
    ensure_schema()
    from teacher_app.courses import repository as course_repository
    from teacher_app.learning import access as learning_access

    items: list[dict] = []
    courses = [c for c in course_repository.list_courses() if c.get("pgySteps") and _teacher_may(user, c)] if hasattr(course_repository, "list_courses") else []
    with common_db.read_connection() as (conn, kind):
        accounts = common_db.fetch_all(conn, "SELECT username FROM user_accounts")
    usernames = [str(a.get("username") or "") for a in accounts if a.get("username")]
    for course in courses:
        cid = str(course["id"])
        for username in usernames:
            if username == _username(user):
                continue
            learner = _learner_account(username)
            try:
                if not learning_access.student_may_see_course(learner, cid, learner_view=True):
                    continue
            except Exception:
                continue
            records = records_for(cid, username)
            started = bool(records)
            if not started and not _exam_passed(learner, cid):
                continue
            for step in learner_steps(course, username, exam_passed=True):
                record = step.get("record")
                needs = None
                if step["kind"] != "discussion" and record is None and step.get("waiting") and step.get("detail") == "等臨床教師實作評核":
                    needs = "evaluate"
                elif record and record["status"] == "waiting_teacher":
                    needs = "evaluate"
                elif record and not record["passed"] and record["status"] in ("needs_confirm", "confirmed"):
                    needs = "reassess"
                if needs:
                    items.append({
                        "courseId": cid, "courseTitle": course.get("title") or "", "group": course.get("group"),
                        "learner": username, "learnerName": learner.get("name") or username, "empId": learner.get("empId") or "",
                        "kind": step["kind"], "label": step["title"], "needs": needs, "record": record,
                        "items": RATING_ITEMS[step["kind"]],
                    })
    return items


def evaluate(user, *, course_id: str, learner: str, step: str, record_id: str = "", ratings=None, score=None, feedback: str = "") -> dict:
    course = _course(course_id)
    if not _teacher_may(user, course):
        raise StepError("權限不足：只能評核自己組別的課程。", 403)
    if step not in (course.get("pgySteps") or []):
        raise StepError("這門課沒有這個評核步驟。")
    if learner == _username(user):
        raise StepError("不能評核自己。", 403)
    feedback = str(feedback or "").strip()[:4000]
    items = RATING_ITEMS[step]
    clean_ratings: list[dict] = []
    if items:
        if not isinstance(ratings, list) or len(ratings) != len(items):
            raise StepError(f"請完成全部 {len(items)} 項評分。")
        for index, name in enumerate(items):
            try:
                value = int((ratings[index] or {}).get("rating") if isinstance(ratings[index], dict) else ratings[index])
            except (TypeError, ValueError):
                value = 0
            if value not in RATING_HINTS:
                raise StepError(f"第 {index + 1} 項「{name}」尚未評分。")
            clean_ratings.append({"item": name, "rating": value})
        final = sum(r["rating"] for r in clean_ratings) / len(clean_ratings) / 5 * 100
    else:
        try:
            final = float(score)
        except (TypeError, ValueError):
            raise StepError("請填 0～100 分。")
        if not 0 <= final <= 100:
            raise StepError("請填 0～100 分。")
        if not feedback:
            raise StepError("請填寫意見回饋。")
    passed = final >= PASSING_SCORE
    record = _get(record_id) if record_id else current(records_for(course_id, learner), step)
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        if record is None:
            if step == "discussion":
                raise StepError("學員還沒送出討論紀錄。")
            record_id = _insert(conn, kind, course_id=course_id, learner=learner, step=step, attempt=1, status="waiting_teacher")
        else:
            if record["courseId"] != course_id or record["learner"] != learner or record["kind"] != step:
                raise StepError("評核紀錄不相符。")
            if record["status"] != "waiting_teacher":
                raise StepError("這筆已評核過；未達標請按「安排重評」。", 409)
            record_id = record["id"]
        conn.execute(
            f"UPDATE pgy_course_records SET status='needs_confirm',ratings={ph},score={ph},passed={ph},"
            f"teacher_feedback={ph},teacher_username={ph},teacher_name={ph},evaluated_at={ph} WHERE id={ph}",
            (json.dumps(clean_ratings, ensure_ascii=False), final, int(passed), feedback,
             _username(user), str(user.get("name") or _username(user)), _now(), record_id),
        )
    _audit(user, "pgy.course_record.evaluate", record_id, course, {"learner": learner, "kind": step, "score": round(final), "passed": passed})
    return {"ok": True, "id": record_id, "score": round(final), "passed": passed}


def confirm(user, record_id: str) -> dict:
    record = _get(record_id)
    if not record or record["learner"] != _username(user):
        raise StepError("找不到這筆評核紀錄。", 404)
    if record["status"] != "needs_confirm":
        raise StepError("這筆評核目前不需要確認。", 409)
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute(f"UPDATE pgy_course_records SET status='confirmed',confirmed_at={ph} WHERE id={ph}", (_now(), record_id))
    _audit(user, "pgy.course_record.learner_confirm", record_id, {"group": ""}, {"kind": record["kind"]})
    return {"ok": True}


def reassess(user, record_id: str) -> dict:
    record = _get(record_id)
    if not record:
        raise StepError("找不到這筆評核紀錄。", 404)
    course = _course(record["courseId"])
    if not _teacher_may(user, course):
        raise StepError("權限不足：只能處理自己組別的課程。", 403)
    if record["passed"] or record["status"] not in ("needs_confirm", "confirmed") or record["superseded"]:
        raise StepError("只有未達標的評核可以安排重評。", 409)
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute(f"UPDATE pgy_course_records SET superseded=1 WHERE id={ph}", (record_id,))
        # 討論紀錄重評由學員重寫；實作評核直接回到臨床教師待評核清單。
        new_id = None
        if record["kind"] != "discussion":
            new_id = _insert(conn, kind, course_id=record["courseId"], learner=record["learner"], step=record["kind"],
                             attempt=record["attempt"] + 1, status="waiting_teacher")
    _audit(user, "pgy.course_record.reassess", record_id, course, {"newId": new_id, "learner": record["learner"]})
    return {"ok": True, "id": new_id}


def register_course_step_routes(app):
    from teacher_app.learning.routes import _user

    def guarded(fn):
        def view(*args, **kwargs):
            user, denied = _user(app)
            if denied:
                return denied
            try:
                return jsonify(fn(user, *args, **kwargs))
            except StepError as error:
                return jsonify({"error": str(error)}), error.status
        view.__name__ = f"pgy_course_step_{fn.__name__}"
        return view

    def discussion(user, course_id):
        return submit_discussion(user, str(course_id), (request.get_json(silent=True) or {}).get("text", ""))

    def pending(user):
        return {"items": pending_for_teacher(user), "ratingHints": RATING_HINTS, "passingScore": PASSING_SCORE}

    def do_evaluate(user):
        body = request.get_json(silent=True) or {}
        return evaluate(user, course_id=str(body.get("courseId") or ""), learner=str(body.get("learner") or ""),
                        step=str(body.get("kind") or ""), record_id=str(body.get("recordId") or ""),
                        ratings=body.get("ratings"), score=body.get("score"), feedback=body.get("feedback", ""))

    def do_confirm(user, record_id):
        return confirm(user, str(record_id))

    def do_reassess(user, record_id):
        return reassess(user, str(record_id))

    app.add_url_rule("/api/pgy/course/<course_id>/discussion", view_func=guarded(discussion), methods=["POST"])
    app.add_url_rule("/api/pgy/course-records/pending", view_func=guarded(pending), methods=["GET"])
    app.add_url_rule("/api/pgy/course-records/evaluate", view_func=guarded(do_evaluate), methods=["POST"])
    app.add_url_rule("/api/pgy/course-records/<record_id>/confirm", view_func=guarded(do_confirm), methods=["POST"])
    app.add_url_rule("/api/pgy/course-records/<record_id>/reassess", view_func=guarded(do_reassess), methods=["POST"])
    return app


__all__ = ["register_course_step_routes", "learner_steps", "PASSING_SCORE"]
