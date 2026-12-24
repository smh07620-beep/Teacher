"""Teacher 7.1 M2 PGY competency/progress matrix projection.

The matrix reports evaluation records and assigned PGY course progress (0–100).
It does not invent a new proficiency score or mutate evaluation state.
"""
from __future__ import annotations

import datetime as dt
from statistics import mean
from typing import Any, Mapping, Optional, Sequence

from teacher_app.command_center.scope import visible_learners
from teacher_app.common.db import get_connection, placeholder
from teacher_app.pgy.course_steps import ensure_schema, records_for


ASSESSMENT_TYPES = (
    ("discussion", "討論紀錄"),
    ("dops", "DOPS"),
    ("mini_cex", "MINI-CEX"),
    ("ipe", "跨領域 IPE"),
)
ASSESSMENT_KEYS = {key for key, _label in ASSESSMENT_TYPES}


def _parse_datetime(value: Any) -> Optional[dt.datetime]:
    text = str(value or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _in_clause(kind: str, values: Sequence[str]) -> str:
    ph = placeholder(kind)
    return ",".join(ph for _ in values)


def load_assignment_rows(usernames: Sequence[str]) -> list[dict[str, Any]]:
    """One row per assigned PGY course; "finalized" once every step is done."""
    from teacher_app.common import bulk
    from teacher_app.courses import repository as course_repository
    from teacher_app.learning import access as learning_access
    from teacher_app.learning.page_routes import course_page
    from teacher_app.pgy.course_steps import active_accounts

    wanted = {str(value).strip().lower() for value in usernames if str(value).strip()}
    if not wanted:
        return []
    rows = []
    with bulk.bulk_reads():
        courses = [course for course in course_repository.list_courses("pgy", None, False)]
        for learner in active_accounts() if courses else []:
            username = str(learner.get("username") or "").strip().lower()
            if username not in wanted:
                continue
            for course in courses:
                course_id = str(course["id"])
                if not learning_access.student_may_see_course(learner, course_id, learner_view=True):
                    continue
                page = course_page(learner, course_id)
                if not page:
                    continue
                rows.append({
                    "id": f"{course_id}:{username}", "learner_username": username, "group_key": page["group"],
                    "title": page["title"], "status": "finalized" if page["completed"] else "assigned",
                    # endDate 是台灣日期，當天結束才算逾期。
                    "due_at": f"{page['endDate'][:10]}T23:59:59+08:00" if page["endDate"] else "",
                    "updated_at": max((r["confirmedAt"] for r in records_for(course_id, username)), default=""),
                })
    return rows


def load_assessment_rows(emp_ids: Sequence[str]) -> list[dict[str, Any]]:
    """Evaluated discussion / DOPS / mini-CEX records; replaced attempts are left out."""
    values = [str(value).strip() for value in emp_ids if str(value).strip()]
    if not values:
        return []
    ensure_schema()
    conn, kind = get_connection()
    try:
        marks = _in_clause(kind, values)
        rows = conn.execute(
            f"""
            SELECT r.id,r.kind AS assessment_type,u.emp_id,r.evaluated_at AS assessment_date,
                   r.score AS overall_score,'completed' AS status,r.evaluated_at AS created_at
            FROM pgy_course_records r JOIN user_accounts u ON u.username=r.learner_username
            WHERE r.evaluated_at<>'' AND r.superseded=0 AND u.emp_id IN ({marks})
            ORDER BY r.evaluated_at DESC
            """,
            tuple(values),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _score(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _cell(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"count": 0, "averageScore": None, "latestScore": None, "latestDate": ""}
    scores = [_score(row.get("overall_score")) for row in rows]
    latest = max(
        rows,
        key=lambda row: _parse_datetime(row.get("assessment_date") or row.get("created_at"))
        or dt.datetime.min.replace(tzinfo=dt.timezone.utc),
    )
    return {
        "count": len(rows),
        "averageScore": round(mean(scores), 2),
        "latestScore": round(_score(latest.get("overall_score")), 2),
        "latestDate": str(latest.get("assessment_date") or latest.get("created_at") or ""),
    }


def project_matrix(
    scope: Mapping[str, Any],
    learners: Sequence[Mapping[str, Any]],
    assignments: Sequence[Mapping[str, Any]],
    assessments: Sequence[Mapping[str, Any]],
    *,
    now: Optional[dt.datetime] = None,
) -> dict[str, Any]:
    current = now or dt.datetime.now(dt.timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=dt.timezone.utc)
    current = current.astimezone(dt.timezone.utc)

    assignment_by_user: dict[str, list[Mapping[str, Any]]] = {}
    for row in assignments:
        assignment_by_user.setdefault(str(row.get("learner_username") or "").strip().lower(), []).append(row)

    assessment_by_emp: dict[str, list[Mapping[str, Any]]] = {}
    for row in assessments:
        if str(row.get("assessment_type") or "") not in ASSESSMENT_KEYS:
            continue
        if str(row.get("status") or "completed") != "completed":
            continue
        assessment_by_emp.setdefault(str(row.get("emp_id") or "").strip(), []).append(row)

    output = []
    all_scores: list[float] = []
    total_assignments = completed_assignments = overdue_assignments = 0

    for learner in learners:
        username = str(learner.get("username") or "").strip().lower()
        emp_id = str(learner.get("empId") or "").strip()
        learner_assignments = [
            row for row in assignment_by_user.get(username, [])
            if str(row.get("status") or "") != "cancelled"
        ]
        completed = sum(1 for row in learner_assignments if str(row.get("status") or "") == "finalized")
        overdue = 0
        for row in learner_assignments:
            if str(row.get("status") or "") == "finalized":
                continue
            due = _parse_datetime(row.get("due_at"))
            if due and due < current:
                overdue += 1

        learner_assessments = assessment_by_emp.get(emp_id, [])
        competencies = {}
        for key, _label in ASSESSMENT_TYPES:
            rows = [row for row in learner_assessments if str(row.get("assessment_type") or "") == key]
            competencies[key] = _cell(rows)

        scores = [_score(row.get("overall_score")) for row in learner_assessments]
        all_scores.extend(scores)
        total = len(learner_assignments)
        progress_percent = round((completed / total) * 100, 1) if total else 0.0
        coverage_types = sum(1 for item in competencies.values() if item["count"])

        total_assignments += total
        completed_assignments += completed
        overdue_assignments += overdue
        output.append({
            "username": username,
            "name": str(learner.get("name") or ""),
            "empId": emp_id,
            "group": str(learner.get("group") or ""),
            "progress": {
                "assignmentsTotal": total,
                "assignmentsCompleted": completed,
                "assignmentsOverdue": overdue,
                "percent": progress_percent,
            },
            "assessmentSummary": {
                "count": len(learner_assessments),
                "averageScore": round(mean(scores), 2) if scores else None,
                "coverageTypes": coverage_types,
                "coverageTotal": len(ASSESSMENT_TYPES),
            },
            "competencies": competencies,
        })

    output.sort(key=lambda item: (item["group"], item["name"], item["empId"]))
    return {
        "scope": dict(scope),
        "generatedAt": current.isoformat(),
        "assessmentTypes": [{"key": key, "label": label} for key, label in ASSESSMENT_TYPES],
        "summary": {
            "learners": len(output),
            "assignments": total_assignments,
            "assignmentsCompleted": completed_assignments,
            "assignmentsOverdue": overdue_assignments,
            "assignmentCompletionPercent": round((completed_assignments / total_assignments) * 100, 1)
            if total_assignments else 0.0,
            "assessments": sum(item["assessmentSummary"]["count"] for item in output),
            "averageAssessmentScore": round(mean(all_scores), 2) if all_scores else None,
        },
        "learners": output,
        "interpretation": "matrix_by_formal_assessment_tool",
    }


def build_competency_matrix(user: Optional[Mapping[str, Any]], *, now: Optional[dt.datetime] = None) -> dict[str, Any]:
    scope, learners = visible_learners(user)
    assignments = load_assignment_rows([item["username"] for item in learners])
    assessments = load_assessment_rows([item["empId"] for item in learners])
    return project_matrix(scope, learners, assignments, assessments, now=now)
