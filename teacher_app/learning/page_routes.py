"""Learner pages (2026-12 redesign): one call per screen.

GET /api/learn/group?area=&group=   組別頁：要完成的、課程（分段、狀態、下一步）、參考資料
GET /api/learn/course/<course_id>   課程頁：步驟（教材 → 考試）、下一步

Read-only projections over the existing canonical services (course visibility,
assignment gate, progress, completion).  The learner reading area always asks
with the learner view, so staff who are also learners only see what is
assigned to them here; management pages keep their own endpoints.
"""
from __future__ import annotations

import datetime
from typing import Any, Mapping
from urllib.parse import urlencode

from flask import jsonify, request

from teacher_app.common import bulk, scope

GROUP_LABELS = {
    "grpBio": "生化組", "grpMicro": "鏡檢組", "grpSero": "血清組", "grpBB": "血庫組",
    "grpBact": "細菌組", "grpHema": "血液組", "grpNew": "PGY 新人共通", "grpPgyDocs": "PGY 資料",
}
GROUP_BLURBS = {
    "grpBio": "生化檢驗・儀器分析", "grpMicro": "形態觀察・標片判讀", "grpSero": "免疫檢驗・血清學",
    "grpBB": "血液安全・輸血醫學", "grpBact": "微生物檢驗・感染控制", "grpHema": "血球分析・血液疾病",
    "grpNew": "PGY 共通訓練", "grpPgyDocs": "PGY 參考資料",
}

STATUS_LABEL = {"late": "逾期", "doing": "進行中", "new": "未開始", "done": "已完成"}
STATUS_ORDER = {"late": 0, "doing": 1, "new": 2, "done": 3}


def reader_url(area: str, group: str, course_id: str, material_id: str) -> str:
    query = {"area": area, "group": group, "module": "materials", "materialId": material_id, "from": "course"}
    if course_id:
        query["courseId"] = course_id
    return "/system?" + urlencode(query)


def exam_url(area: str, group: str, course_id: str, exam_id: str) -> str:
    query = {"area": area, "group": group, "module": "exam", "examId": exam_id, "from": "course"}
    if course_id:
        query["courseId"] = course_id
    return "/system?" + urlencode(query)


TAIPEI = datetime.timezone(datetime.timedelta(hours=8))


def _today() -> str:
    # 主機是 UTC；逾期以台灣日期判斷，否則每天早上 8 點前會差一天。
    return datetime.datetime.now(TAIPEI).date().isoformat()


def _assignment_due(user: Mapping[str, Any]) -> dict[str, str]:
    """course id -> assigned due time (UTC ISO); empty when no due date was set."""
    from teacher_app.learning import assignment_service

    try:
        return {str(a.get("courseId") or ""): str(a.get("dueAt") or "") for a in assignment_service.list_for_user(user)}
    except Exception:
        return {}


def with_deadline(course: Mapping[str, Any], due_by_course: Mapping[str, str]) -> dict:
    """The learner's own assigned due date wins over the course end date."""
    due = str(due_by_course.get(str(course.get("id") or "")) or "")
    if not due:
        return dict(course)
    try:
        when = datetime.datetime.fromisoformat(due.replace("Z", "+00:00"))
    except ValueError:
        return dict(course)
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    return {**course, "endDate": when.astimezone(TAIPEI).date().isoformat(),
            "pastDue": when < datetime.datetime.now(datetime.timezone.utc)}


def _overdue(course: Mapping[str, Any]) -> bool:
    if "pastDue" in course:
        return bool(course["pastDue"])
    end = str(course.get("endDate") or "").strip()[:10]
    return bool(end) and end < _today()


def _passed(record: Mapping[str, Any]) -> bool:
    try:
        return record.get("reviewStatus") == "completed" and int(record.get("score", 0)) >= int(record.get("passingScore", 80) or 80)
    except (TypeError, ValueError):
        return False


def course_status(course: Mapping[str, Any], *, completion: Mapping[str, Any] | None, has_attempt: bool) -> str:
    completion = completion or {}
    if completion.get("completed"):
        return "done"
    if _overdue(course):
        return "late"
    if int(completion.get("materialsCompleted") or 0) > 0 or has_attempt:
        return "doing"
    return "new"


def _progress(user: Mapping[str, Any], area: str, group: str) -> dict:
    from teacher_app.learning import progress_service

    try:
        return bulk.remember(
            ("page_progress", str(user.get("username") or ""), area, group),
            lambda: progress_service.my_progress(user, area=area, group=group),
        )
    except Exception:
        return {"courses": [], "records": [], "materialsCompleted": {}}


def _visible_courses(user: Mapping[str, Any], area: str, group: str) -> list[dict]:
    from teacher_app.courses import repository as course_repository
    from teacher_app.courses import visibility as course_visibility

    courses = course_repository.list_courses(area, group, False)
    visible = course_visibility.filter_courses_for_user(user, courses)
    return course_visibility.add_personally_assigned_courses(user, visible, requested_group=group)


def _course_next(user, course: Mapping[str, Any], area: str, group: str, status: str) -> dict:
    """Where the one green button on the card goes."""
    from teacher_app.learning import gate as learning_gate

    course_id = str(course.get("id") or "")
    if status == "done":
        return {"label": "再看一次", "href": f"/c/{course_id}"}
    try:
        bundle = learning_gate.learner_bundle(user, course_id, include_checkpoints=False)
    except Exception:
        return {"label": "開始", "href": f"/c/{course_id}"}
    for material in bundle.get("materials", []):
        if not material.get("completed"):
            return {"label": "繼續" if status == "doing" else "開始", "href": f"/c/{course_id}"}
    return {"label": "去考試", "href": f"/c/{course_id}"}


def group_page(user: Mapping[str, Any], area: str, group: str) -> dict:
    from teacher_app.learning import access as learning_access
    from teacher_app.materials import companions as material_companions
    from teacher_app.materials import repository as material_repository

    progress = _progress(user, area, group)
    completion_by_id = {str(c.get("id") or ""): c for c in progress.get("courses", [])}
    attempted = {str(r.get("courseId") or "") for r in progress.get("records", [])}
    due_by_course = _assignment_due(user)
    cards = []
    for course in _visible_courses(user, area, group):
        course = with_deadline(course, due_by_course)
        course_id = str(course.get("id") or "")
        completion = completion_by_id.get(course_id)
        status = course_status(course, completion=completion, has_attempt=course_id in attempted)
        cards.append({
            "id": course_id,
            "title": course.get("title") or "未命名課程",
            "section": str(course.get("section") or "").strip(),
            "status": status,
            "statusLabel": STATUS_LABEL[status],
            "endDate": course.get("endDate") or "",
            "estimatedMinutes": int(course.get("estimatedMinutes") or 0),
            "materialsTotal": int((completion or {}).get("materialsTotal") or 0),
            "materialsCompleted": int((completion or {}).get("materialsCompleted") or 0),
            "examRequired": bool((completion or {}).get("examRequired")),
            "fromGroup": course.get("assignedFromGroup") or "",
            "next": _course_next(user, course, area, group, status),
        })
    cards.sort(key=lambda c: (STATUS_ORDER[c["status"]], c["endDate"] or "9999", c["title"]))

    references = []
    try:
        for item in material_companions.learning_items(material_repository.list_uploaded_materials(include_inactive=False)):
            if item.get("courseId") or item.get("area") != area or item.get("group") != group:
                continue
            if not learning_access.can_access_learning_item(user, item, learner_view=True):
                continue
            references.append({
                "id": str(item.get("id") or ""),
                "title": str(item.get("title") or item.get("filename") or "未命名資料"),
                "kind": str(item.get("materialType") or item.get("type") or item.get("fileType") or ""),
                "href": reader_url(area, group, "", str(item.get("id") or "")),
            })
    except Exception:
        references = []

    urgent = next((c for c in cards if c["status"] in {"late", "doing"}), None) or next((c for c in cards if c["status"] == "new"), None)
    sections = sorted({c["section"] for c in cards if c["section"]})
    return {
        "area": area,
        "group": group,
        "groupLabel": GROUP_LABELS.get(group, group),
        "groupBlurb": GROUP_BLURBS.get(group, ""),
        "pending": sum(1 for c in cards if c["status"] != "done"),
        "urgent": urgent,
        "sections": sections,
        "courses": cards,
        "references": references,
    }


def course_page(user: Mapping[str, Any], course_id: str, *, include_pgy: bool = True) -> dict | None:
    from teacher_app.courses import repository as course_repository
    from teacher_app.learning import gate as learning_gate

    course = course_repository.get_course(course_id)
    if not course:
        return None
    course = with_deadline(course, _assignment_due(user))
    area = scope.normalize_area(course.get("area"))
    group = scope.normalize_group(course.get("group"))
    bundle = learning_gate.learner_bundle(user, course_id, include_checkpoints=False)
    progress = _progress(user, area, group)
    records = [r for r in progress.get("records", []) if str(r.get("courseId") or "") == course_id]
    best: dict[str, dict] = {}
    for record in records:
        exam_id = str(record.get("quizCategoryId") or "")
        current = best.get(exam_id)
        if current is None or int(record.get("score") or 0) > int(current.get("score") or 0):
            best[exam_id] = record

    steps = []
    for material in bundle.get("materials", []):
        steps.append({
            "kind": "material",
            "id": material["id"],
            "title": material["title"],
            "done": bool(material.get("completed")),
            "progress": material.get("progress") or 0,
            "reviewPages": material.get("reviewPages") or [],
            "href": reader_url(area, group, course_id, material["id"]),
        })
    for exam in bundle.get("exams", []):
        record = best.get(exam["id"])
        passed = bool(record and _passed(record))
        pending_review = bool(record and record.get("reviewStatus") != "completed")
        steps.append({
            "kind": "exam",
            "id": exam["id"],
            "title": exam["title"],
            "done": passed,
            "locked": bool(exam.get("locked")) and not passed,
            "score": int(record.get("score") or 0) if record else None,
            "passingScore": int((record or {}).get("passingScore") or 80),
            "failed": bool(record) and not passed and not pending_review,
            "waiting": pending_review,
            "href": exam_url(area, group, course_id, exam["id"]),
        })

    if include_pgy and course.get("pgySteps"):
        from teacher_app.pgy import course_steps

        exam_passed = all(s["done"] for s in steps)
        from teacher_app.pgy import record_photos

        # 進度大表一次算很多人，不需要相片。
        own = [] if bulk.active() else [r["id"] for r in course_steps.records_for(course_id, str(user.get("username") or "")) if r["evaluatedAt"]]
        photos = record_photos.for_records(own)
        for extra in course_steps.learner_steps(course, str(user.get("username") or ""), exam_passed=exam_passed):
            record = extra.get("record") or {}
            steps.append({
                "kind": extra["kind"],
                "title": extra["title"],
                "done": bool(extra.get("done")),
                "waiting": bool(extra.get("waiting")),
                "failed": bool(extra.get("failed")),
                "action": extra.get("action") or "",
                "detail": extra.get("detail") or "",
                "draft": extra.get("draft") or "",
                "recordId": record.get("id") or "",
                "learnerText": record.get("learnerText") or "",
                "teacherFeedback": record.get("teacherFeedback") or "",
                "teacherName": record.get("teacherName") or "",
                "ratings": record.get("ratings") or [],
                "photos": record_photos.urls(photos.get(record.get("id") or "", [])),
                "score": record.get("score") if record else None,
                "history": [{"score": h["score"], "attempt": h["attempt"], "evaluatedAt": h["evaluatedAt"]} for h in extra.get("history", [])],
            })

    next_step = None
    for index, step in enumerate(steps):
        if step["done"] or step.get("waiting"):
            continue
        if step["kind"] == "exam" and step.get("locked"):
            continue
        next_step = index
        break
    missing = [s["title"] for s in steps if s["kind"] == "material" and not s["done"]]
    done_count = sum(1 for s in steps if s["done"])
    return {
        "id": course_id,
        "title": course.get("title") or "未命名課程",
        "desc": course.get("desc") or "",
        "area": area,
        "group": group,
        "groupLabel": GROUP_LABELS.get(group, group),
        "endDate": course.get("endDate") or "",
        "overdue": _overdue(course) and done_count < len(steps),
        "steps": steps,
        "doneCount": done_count,
        "next": next_step,
        "missingForExam": missing,
        "completed": bool(steps) and done_count == len(steps),
        "pgySteps": list(course.get("pgySteps") or []),
    }


def passport_page(user: Mapping[str, Any]) -> dict:
    """PGY 訓練護照：只用來看。每個要項旁「前往 →」回課程頁做事。"""
    from teacher_app.courses.repository import PGY_STEP_KINDS

    items = []
    for group in GROUP_LABELS:
        for course in _visible_courses(user, "pgy", group):
            course_id = str(course.get("id") or "")
            try:
                data = course_page(user, course_id)
            except Exception:
                data = None
            if not data:
                continue
            exams = [s for s in data["steps"] if s["kind"] == "exam"]
            evaluations = [s for s in data["steps"] if s["kind"] in PGY_STEP_KINDS]
            items.append({
                "id": course_id,
                "title": data["title"],
                "section": str(course.get("section") or "").strip(),
                "group": group,
                "groupLabel": GROUP_LABELS.get(group, group),
                "done": data["completed"],
                "doneCount": data["doneCount"],
                "total": len(data["steps"]),
                "exam": [{"title": s["title"], "score": s.get("score"), "done": s["done"]} for s in exams],
                "evaluations": [{"title": s["title"], "score": s.get("score"), "done": s["done"], "waiting": s.get("waiting", False)} for s in evaluations],
                "href": f"/c/{course_id}",
            })
    items.sort(key=lambda i: (i["section"] or "~", i["groupLabel"], i["title"]))
    return {
        "name": str(user.get("name") or user.get("username") or ""),
        "total": len(items),
        "done": sum(1 for i in items if i["done"]),
        "items": items,
    }


def register_learner_page_routes(app):
    from teacher_app.learning import access as learning_access
    from teacher_app.learning.routes import _user

    @app.get("/api/learn/group")
    def learn_group_page():
        user, denied = _user(app)
        if denied:
            return denied
        area = scope.normalize_area(request.args.get("area", "internal"))
        group = scope.normalize_group(request.args.get("group", scope.DEFAULT_GROUP))
        return jsonify(group_page(user, area, group))

    @app.get("/api/learn/course/<course_id>")
    def learn_course_page(course_id):
        user, denied = _user(app)
        if denied:
            return denied
        if not learning_access.student_may_see_course(user, str(course_id), learner_view=True):
            return jsonify({"error": "這門課尚未指派給你，請洽組長。"}), 403
        data = course_page(user, str(course_id))
        if data is None:
            return jsonify({"error": "找不到這門課。"}), 404
        return jsonify(data)

    @app.get("/api/learn/passport")
    def learn_passport_page():
        user, denied = _user(app)
        if denied:
            return denied
        return jsonify(passport_page(user))

    return app


__all__ = ["passport_page", "course_page", "course_status", "group_page", "register_learner_page_routes"]
