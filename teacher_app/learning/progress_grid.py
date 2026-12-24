"""學員進度大表（2026-12 改版）：一列一位學員、一欄一門課（PGY 為訓練要項）。

GET /api/progress/grid?area=pgy&group=grpBio          格狀資料
GET /api/progress/grid.csv?area=pgy&group=grpBio      同一份資料輸出（Excel 可直接開）
POST /api/progress/remind {courseId, username}        提醒卡住的那一方（學員或評核老師）
GET /api/progress/learner?username=...&area=pgy       個人訓練護照（教師檢視）

權限：教學管理者可看所有組別；組長、臨床教師只看自己組別（server 端檢查）。
不以報到日計算週數；逾期只依課程指派時設定的完成期限。
"""
from __future__ import annotations

import csv
import io
from typing import Any, Mapping

from flask import Response, jsonify, request

from teacher_app.common import bulk, scope
from teacher_app.common.auth import has_permission
from teacher_app.learning import feedback_repository
from teacher_app.learning import reminders as learning_reminders

STATUS_ORDER = ("late", "failed", "waiting", "doing", "new", "done")
STATUS_LABEL = {
    "done": "已完成", "doing": "進行中", "waiting": "等老師評核", "failed": "未通過",
    "late": "逾期", "new": "未開始",
}


class GridError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def allowed_group(user: Mapping[str, Any], group: str) -> str:
    group = scope.normalize_group(group)
    if has_permission(user, "student.view_all"):
        return group
    if has_permission(user, "student.view_group") or has_permission(user, "student.view_assigned"):
        own = scope.normalize_group(user.get("preferredGroup") or user.get("preferred_group"))
        if own and own == group:
            return group
        raise GridError("只能查看自己組別的學員進度。", 403)
    raise GridError("權限不足：此頁限教師、組長與教學管理者。", 403)


def _learners() -> list[dict]:
    from teacher_app.pgy.course_steps import active_accounts

    return [user for user in active_accounts() if user.get("active") is not False and not user.get("disabled")]


def _cell(learner: Mapping[str, Any], course: Mapping[str, Any]) -> dict | None:
    from teacher_app.learning import access as learning_access
    from teacher_app.learning.page_routes import course_page

    course_id = str(course.get("id") or "")
    try:
        if not learning_access.student_may_see_course(learner, course_id, learner_view=True):
            return None
        data = course_page(learner, course_id)
    except Exception:
        return None
    if not data:
        return None
    steps = data["steps"]
    stuck = next((s for s in steps if not s.get("done")), None)
    if data["completed"]:
        status = "done"
    elif any(s.get("failed") for s in steps):
        status = "failed"
    elif stuck and stuck.get("waiting"):
        # 球在老師手上：狀態維持「等老師評核」，逾期另外標示。
        status = "waiting"
    elif data.get("overdue"):
        status = "late"
    elif data["doneCount"]:
        status = "doing"
    else:
        status = "new"
    scores = [f"{s['title']} {s['score']} 分" for s in steps if s.get("score") not in (None, "") and s.get("done")]
    return {
        "status": status,
        "label": STATUS_LABEL[status] + ("（已逾期）" if data.get("overdue") and status != "late" else ""),
        "overdue": bool(data.get("overdue")),
        "doneCount": data["doneCount"],
        "total": len(steps),
        "stuckAt": (stuck or {}).get("title") or "",
        "stuckDetail": (stuck or {}).get("detail") or "",
        "stuckKind": (stuck or {}).get("kind") or "",
        "stuckWaiting": bool((stuck or {}).get("waiting")),
        "scores": scores,
    }


def grid(user: Mapping[str, Any], area: str, group: str) -> dict:
    with bulk.bulk_reads():
        return _grid(user, area, group)


def _grid(user: Mapping[str, Any], area: str, group: str) -> dict:
    from teacher_app.courses import repository as course_repository
    from teacher_app.learning.page_routes import GROUP_LABELS

    area = "pgy" if area == "pgy" else "internal"
    group = allowed_group(user, group)
    courses = [c for c in course_repository.list_courses(area, group, False) if c.get("active", True)]
    feedback = feedback_repository.averages(c["id"] for c in courses)
    reminded = learning_reminders.last_sent([str(c["id"]) for c in courses])
    courses.sort(key=lambda c: (str(c.get("section") or "~"), int(c.get("sortOrder") or 0), str(c.get("title") or "")))
    rows = []
    for learner in _learners():
        if learner.get("username") == user.get("username"):
            continue
        cells = {str(c["id"]): _cell(learner, c) for c in courses}
        if not any(cells.values()):
            continue
        visible = [c for c in cells.values() if c]
        for course_id, value in cells.items():
            if value:
                value["remindedAt"] = reminded.get((course_id, str(learner.get("username") or "")), "")
        rows.append({
            "username": learner.get("username"),
            "name": learner.get("name") or learner.get("username"),
            "empId": learner.get("empId") or "",
            "group": learner.get("preferredGroup") or "",
            "cells": cells,
            "done": sum(1 for c in visible if c["status"] == "done"),
            "total": len(visible),
            "problem": any(c["overdue"] or c["status"] in ("late", "failed") for c in visible),
        })
    rows.sort(key=lambda r: (not r["problem"], r["empId"] or r["name"]))
    return {
        "area": area,
        "group": group,
        "groupLabel": GROUP_LABELS.get(group, group),
        "courses": [{"id": str(c["id"]), "title": c.get("title") or "", "section": c.get("section") or "", "endDate": c.get("endDate") or "",
                     "feedback": feedback.get(str(c["id"]))} for c in courses],
        "rows": rows,
        "statusLabels": STATUS_LABEL,
        "canRemind": learning_reminders.may_remind(user),
        "canSwitchGroup": has_permission(user, "student.view_all"),
        "groups": [{"id": key, "label": label} for key, label in GROUP_LABELS.items()],
    }


def grid_csv(data: Mapping[str, Any]) -> str:
    buffer = io.StringIO()
    buffer.write("﻿")  # Excel 開啟中文不亂碼
    writer = csv.writer(buffer)
    writer.writerow(["工號", "姓名", "完成"] + [c["title"] for c in data["courses"]])
    for row in data["rows"]:
        line = [row["empId"], row["name"], f"{row['done']}/{row['total']}"]
        for course in data["courses"]:
            cell = row["cells"].get(course["id"])
            if not cell:
                line.append("—")
            else:
                text = cell["label"]
                if cell["scores"]:
                    text += "（" + "、".join(cell["scores"]) + "）"
                elif cell["status"] not in ("done", "new"):
                    text += f"（卡在：{cell['stuckAt']}）"
                line.append(text)
        writer.writerow(line)
    return buffer.getvalue()


def learner_passport(user: Mapping[str, Any], username: str) -> dict:
    from teacher_app.auth import repository as auth_repository
    from teacher_app.auth import service as auth_service
    from teacher_app.learning.page_routes import passport_page

    account = auth_repository.find_user(username)
    if not account:
        raise GridError("找不到這位學員。", 404)
    learner = auth_service.public_user(account, include_roles=True)
    allowed_group(user, str(learner.get("preferredGroup") or ""))
    return passport_page(learner)


def register_progress_grid_routes(app):
    from teacher_app.learning.routes import _user

    def guarded(fn, name):
        def view():
            user, denied = _user(app)
            if denied:
                return denied
            try:
                return fn(user)
            except GridError as error:
                return jsonify({"error": str(error)}), error.status
        view.__name__ = name
        return view

    def grid_json(user):
        return jsonify(grid(user, request.args.get("area", "pgy"), request.args.get("group", "")))

    def grid_file(user):
        data = grid(user, request.args.get("area", "pgy"), request.args.get("group", ""))
        filename = f"{data['groupLabel']}_學員進度.csv"
        from urllib.parse import quote

        return Response(grid_csv(data), mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})

    def learner_json(user):
        return jsonify(learner_passport(user, str(request.args.get("username") or "")))

    def remind(user):
        body = request.get_json(silent=True) or {}
        return jsonify(learning_reminders.remind(user, str(body.get("courseId") or ""), str(body.get("username") or "")))

    app.add_url_rule("/api/progress/remind", view_func=guarded(remind, "progress_remind"), methods=["POST"])
    app.add_url_rule("/api/progress/grid", view_func=guarded(grid_json, "progress_grid_json"), methods=["GET"])
    app.add_url_rule("/api/progress/grid.csv", view_func=guarded(grid_file, "progress_grid_csv"), methods=["GET"])
    app.add_url_rule("/api/progress/learner", view_func=guarded(learner_json, "progress_learner_passport"), methods=["GET"])
    return app
