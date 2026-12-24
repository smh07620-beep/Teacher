"""評鑑資料一鍵打包（2026-12）：學員進度頁選期間與組別，下載一個壓縮檔。

GET /api/progress/review-package.zip?area=pgy&group=grpBio&from=2026-01-01&to=2026-12-31

  00_總表.xlsx          說明、完成率、完成情形、考試成績、評核紀錄、未通過與補訓、課程回饋
  01_訓練計畫_*.docx    該年度的計畫表內容（PGY）
  02_評核表/<學員>/…    期間內評核過的每一份 Word（含未達標的那一次）與相片

權限與學員進度頁相同：教學管理者可選任一組；組長、臨床教師限自己組別（server 端檢查）。
唯讀：只整理既有紀錄，不改任何資料；每次匯出寫入稽核紀錄。
已停用的帳號與課程，期間內有紀錄就一起列出（評鑑時常要看已結訓的學員）。
"""
from __future__ import annotations

import datetime as dt
import io
import tempfile
import zipfile
from typing import Any, Iterable, Mapping

from flask import jsonify, request, send_file

from teacher_app.common import audit, bulk
from teacher_app.common import db as common_db
from teacher_app.learning import feedback_repository
from teacher_app.learning.progress_grid import GridError, _cell, allowed_group

TAIPEI = dt.timezone(dt.timedelta(hours=8))
MAX_DAYS = 1100
AREA_LABELS = {"pgy": "PGY", "internal": "院內教育訓練"}
CASE_KIND = {"retraining": "教材改版重訓", "remediation": "考試未通過補強", "overdue": "逾期追蹤"}
CASE_STATUS = {"open": "已通知", "in_progress": "處理中", "ready_for_retest": "可重測", "resolved": "已結案", "cancelled": "已取消"}


def _today() -> dt.date:
    return dt.datetime.now(TAIPEI).date()


def _day(value: Any) -> str:
    """Taiwan calendar day of a stored timestamp ('' when there is none)."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        when = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text[:10]
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    return when.astimezone(TAIPEI).date().isoformat()


def period(start: str, end: str) -> tuple[str, str]:
    year = _today().year
    try:
        first = dt.date.fromisoformat(start) if start else dt.date(year, 1, 1)
        last = dt.date.fromisoformat(end) if end else dt.date(year, 12, 31)
    except ValueError:
        raise GridError("日期格式不正確。")
    if last < first:
        raise GridError("結束日期不能早於開始日期。")
    if (last - first).days > MAX_DAYS:
        raise GridError("一次最多匯出三年。")
    return first.isoformat(), last.isoformat()


# ---------- 讀資料 ----------

def _accounts() -> list[dict]:
    from teacher_app.auth import repository as auth_repository
    from teacher_app.auth import service as auth_service

    return [{**auth_service.public_user(row, include_roles=True), "enabled": bool(row.get("active", True))}
            for row in auth_repository.list_users()]


def _exam_rows(area: str, group: str) -> list[dict]:
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        return common_db.fetch_all(
            conn,
            "SELECT id,created_at,name,emp_id,quiz_title,quiz_category_id,course_id,score,passing_score,review_status,"
            f"reviewer_name,reviewed_at FROM exam_records WHERE training_area={ph} AND group_key={ph} ORDER BY created_at",
            (area, group),
        )


def _evaluations(course_ids: Iterable[str]) -> list[dict]:
    from teacher_app.pgy import course_steps

    course_steps.ensure_schema()
    ids = list(course_ids)
    if not ids:
        return []
    with common_db.read_connection() as (conn, kind):
        marks = ",".join([common_db.placeholder(kind)] * len(ids))
        rows = common_db.fetch_all(
            conn,
            f"SELECT * FROM pgy_course_records WHERE course_id IN ({marks}) AND evaluated_at<>'' ORDER BY learner_username,created_at",
            tuple(ids),
        )
    return [{**course_steps._row(row), "teacherUsername": row.get("teacher_username") or ""} for row in rows]


def _exam_result(row: Mapping[str, Any]) -> str:
    if str(row.get("review_status") or "completed") != "completed":
        return "待批改"
    return "合格" if int(row.get("score") or 0) >= int(row.get("passing_score") or 80) else "未通過"


def collect(area: str, group: str, start: str, end: str) -> dict:
    """Every sheet's rows, from existing records only."""
    from teacher_app.courses import repository as course_repository
    from teacher_app.learning import intervention_repository
    from teacher_app.pgy.course_steps import fail_reason

    within = lambda value: start <= _day(value) <= end if value else False
    courses = {str(c["id"]): c for c in course_repository.list_courses(area, group, True)}
    accounts = _accounts()
    by_name = {str(a.get("username") or ""): a for a in accounts}
    by_emp = {str(a.get("empId") or ""): a for a in accounts if a.get("empId")}
    title = lambda course_id: str((courses.get(str(course_id or "")) or {}).get("title") or "")
    person = lambda account, emp="", name="": [str((account or {}).get("empId") or emp), str((account or {}).get("name") or name)]

    exams = _exam_rows(area, group)
    exams_now = [row for row in exams if within(row["created_at"])]
    records = _evaluations(courses)
    records_now = [r for r in records if within(r["evaluatedAt"])]

    # 完成情形（截至匯出當天）
    with_records = {str(by_emp[e]["username"]) for e in (str(r["emp_id"]) for r in exams_now) if e in by_emp} | {r["learner"] for r in records_now}
    cells, summary = [], []
    for account in accounts:
        username = str(account.get("username") or "")
        if not account["enabled"] and username not in with_records:
            continue
        done = total = 0
        for course_id, course in courses.items():
            if not course.get("active", True) and username not in with_records:
                continue
            cell = _cell(account, course)
            if not cell:
                continue
            total += 1
            done += cell["status"] == "done"
            days = [_day(r["created_at"]) for r in exams if str(r["course_id"] or "") == course_id and str(r["emp_id"]) == account.get("empId")]
            days += [_day(r["confirmedAt"] or r["evaluatedAt"]) for r in records if r["courseId"] == course_id and r["learner"] == username]
            cells.append([*person(account), str(course.get("title") or ""), cell["label"], f"{cell['doneCount']}/{cell['total']}",
                          "、".join(cell["scores"]), "" if cell["status"] == "done" else cell["stuckAt"], max(days, default="")])
        if total:
            summary.append([*person(account), done, total, round(done / total, 4), "" if account["enabled"] else "已停用"])

    exam_sheet = [[*person(by_emp.get(str(r["emp_id"])), r["emp_id"], r["name"]), title(r["course_id"]), r["quiz_title"], _day(r["created_at"]),
                   "" if _exam_result(r) == "待批改" else int(r["score"] or 0), int(r["passing_score"] or 80), _exam_result(r), r["reviewer_name"] or ""] for r in exams_now]
    evaluation_sheet = [[*person(by_name.get(r["learner"]), name=r["learner"]), title(r["courseId"]), r["label"], r["attempt"], _day(r["evaluatedAt"]),
                         r["score"], "達標" if r["passed"] else fail_reason(r),
                         "\n".join(f"{x.get('item')} {x.get('rating')} 分" for x in r["ratings"]),
                         r["teacherFeedback"], r["teacherName"], _day(r["confirmedAt"])] for r in records_now]

    # 未通過 → 後來怎麼處理
    follow = []
    for r in exams_now:
        if _exam_result(r) != "未通過":
            continue
        later = next((x for x in exams if x["created_at"] > r["created_at"] and x["emp_id"] == r["emp_id"]
                      and x["quiz_category_id"] == r["quiz_category_id"] and x["quiz_title"] == r["quiz_title"] and _exam_result(x) == "合格"), None)
        follow.append([*person(by_emp.get(str(r["emp_id"])), r["emp_id"], r["name"]), title(r["course_id"]), "考試", r["quiz_title"], _day(r["created_at"]),
                       f"{int(r['score'] or 0)} 分，未達 {int(r['passing_score'] or 80)} 分",
                       f"{_day(later['created_at'])} 重考 {int(later['score'] or 0)} 分通過" if later else "尚未通過"])
    for r in records_now:
        if r["passed"]:
            continue
        later = next((x for x in records if x["learner"] == r["learner"] and x["courseId"] == r["courseId"] and x["kind"] == r["kind"]
                      and x["attempt"] > r["attempt"] and x["passed"]), None)
        follow.append([*person(by_name.get(r["learner"]), name=r["learner"]), title(r["courseId"]), "評核", f"{r['label']} 第 {r['attempt']} 次", _day(r["evaluatedAt"]),
                       fail_reason(r), f"{_day(later['evaluatedAt'])} 重評 {later['score']} 分達標" if later else "尚未達標"])
    # 逐門課讀：整批讀有筆數上限，會默默少列。
    for case in (c for course_id in courses for c in intervention_repository.list_interventions(course_id=course_id, limit=1000)):
        if not within(case["createdAt"]):
            continue
        status = CASE_STATUS.get(case["status"], case["status"])
        follow.append([*person(by_name.get(case["username"]), case["empId"], case["username"]), title(case["courseId"]), "補訓通知",
                       CASE_KIND.get(case["kind"], case["kind"]), _day(case["createdAt"]), case["learnerMessage"],
                       f"{status} {_day(case['resolvedAt'])}".strip()])

    averages = feedback_repository.averages(courses)
    feedback_sheet = [[str(courses[i].get("title") or ""), v["average"], v["count"]] for i, v in averages.items()]
    for rows in (summary, cells, exam_sheet, evaluation_sheet, follow):
        rows.sort(key=lambda row: str(row[0]))
    return {"summary": summary, "cells": cells, "exams": exam_sheet, "evaluations": evaluation_sheet, "follow": follow,
            "feedback": feedback_sheet, "records": records_now}


# ---------- 檔案 ----------

SHEETS = (
    ("完成率", "summary", ("工號", "姓名", "已完成", "課程數", "完成率", "備註"), (12, 12, 10, 10, 10, 10)),
    ("完成情形", "cells", ("工號", "姓名", "課程", "狀態", "步驟", "成績", "目前卡在", "最後紀錄日期"), (12, 12, 32, 18, 8, 40, 24, 14)),
    ("考試成績", "exams", ("工號", "姓名", "課程", "考試", "日期", "分數", "及格分數", "結果", "批改者"), (12, 12, 32, 32, 12, 8, 10, 10, 12)),
    ("評核紀錄", "evaluations", ("工號", "姓名", "課程", "評核", "第幾次", "評核日期", "分數", "結果", "各項評分", "教師回饋", "評核教師", "學員確認日期"),
     (12, 12, 32, 20, 8, 12, 8, 24, 32, 40, 12, 14)),
    ("未通過與補訓", "follow", ("工號", "姓名", "課程", "類別", "項目", "日期", "情形", "後續"), (12, 12, 32, 10, 28, 12, 40, 32)),
    ("課程回饋", "feedback", ("課程", "平均（滿分 5）", "份數"), (40, 14, 8)),
)


def workbook(data: Mapping[str, Any], notes: list[str]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = "說明"
    sheet.column_dimensions["A"].width = 90
    for index, line in enumerate(notes, 1):
        cell = sheet.cell(index, 1, line)
        cell.data_type = "s"
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell.font = Font(bold=index == 1, size=14 if index == 1 else 11)
    for name, key, headers, widths in SHEETS:
        sheet = book.create_sheet(name)
        for column, (header, width) in enumerate(zip(headers, widths), 1):
            cell = sheet.cell(1, column, header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="DDEBE7")
            sheet.column_dimensions[get_column_letter(column)].width = width
        for row_index, row in enumerate(data[key], 2):
            for column, value in enumerate(row, 1):
                cell = sheet.cell(row_index, column, value)
                if isinstance(value, str):
                    cell.data_type = "s"  # 學員或老師打的字以 = 開頭時，不可以被 Excel 當成公式
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                if headers[column - 1] == "完成率":
                    cell.number_format = "0%"
        if not data[key]:
            sheet.cell(2, 1, "這段期間沒有資料")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(2, len(data[key]) + 1)}"
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.print_title_rows = "1:1"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def plan_for(start: str) -> tuple[dict | None, str]:
    """The plan of that year (西元或民國皆可); otherwise the active one, said so in the notes."""
    from teacher_app.pgy import training_plan

    year = int(start[:4])
    match = [p for p in training_plan.list_plans() if p["year"] in (str(year), str(year - 1911)) and p["status"] != "draft"]
    match.sort(key=lambda p: p["status"] != "active")
    if match:
        return training_plan.get_plan(match[0]["id"]), ""
    active = training_plan.active_plan()
    if active:
        return active, f"網站上沒有 {year} 年度的訓練計畫，附上的是目前啟用的 {active['year']} 年度版本。"
    return None, "網站上還沒有啟用的訓練計畫，壓縮檔內沒有附計畫表。"


def plan_docx(plan: Mapping[str, Any]) -> bytes:
    import docx
    from docx.enum.section import WD_ORIENT

    from teacher_app.pgy.course_steps import STEP_LABELS

    document = docx.Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width
    document.add_heading(f"{plan['year']} 年度 {plan['title']}", level=1)
    document.add_paragraph("由網站「訓練計畫」內容產生；簽核請以院內歸檔的計畫表正本為準。")
    for stage in plan["content"].get("stages", []):
        document.add_heading(" ".join(x for x in (stage.get("stage"), stage.get("duration")) if x), level=2)
        if stage.get("assessments"):
            document.add_paragraph("評量方式：" + "、".join(stage["assessments"]))
        table = document.add_table(rows=1, cols=5)
        table.style = "Table Grid"
        for cell, text in zip(table.rows[0].cells, ("訓練要項", "教學內容及教材", "訓練目標", "負責教師", "考試後評核")):
            cell.text = text
        for item in stage.get("items", []):
            values = (item.get("name"), item.get("materials"), item.get("goal"), item.get("teacher"),
                      "、".join(STEP_LABELS.get(k, k) for k in item.get("steps", [])))
            for cell, text in zip(table.add_row().cells, values):
                cell.text = str(text or "")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def build(user: Mapping[str, Any], area: str, group: str, start: str, end: str, runtime) -> tuple[str, Any, dict]:
    from teacher_app.learning.page_routes import GROUP_LABELS
    from teacher_app.pgy.course_record_export import _photo_files, _safe, record_docx, record_fields

    area = "pgy" if area == "pgy" else "internal"
    group = allowed_group(user, group)
    start, end = period(start, end)
    label = f"{GROUP_LABELS.get(group, group)} {AREA_LABELS[area]}"
    out = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    with bulk.bulk_reads(), zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        data = collect(area, group, start, end)
        notes = [f"{label} 教育訓練資料", f"資料期間：{start} ～ {end}",
                 f"匯出日期：{_today().isoformat()}　匯出者：{user.get('name') or user.get('username') or ''}",
                 "「考試成績」「評核紀錄」「未通過與補訓」只列資料期間內的紀錄，不合格的那一次也會列出。",
                 "「完成率」「完成情形」是匯出當天的狀態；「課程回饋」是各課程累計到匯出當天。"]
        if area == "pgy":
            plan, note = plan_for(start)
            if note:
                notes.append(note)
            if plan:
                archive.writestr(_safe(f"01_訓練計畫_{plan['year']}年度.docx"), plan_docx(plan))
        used: set[str] = set()
        for record in data["records"]:
            fields = record_fields(record)
            folder = "02_評核表/" + _safe("_".join(x for x in (fields["empId"], fields["name"]) if x))
            name, content = record_docx(record, runtime)
            stem = name.removesuffix(".docx") + f"_第{record['attempt']}次"
            path, n = f"{folder}/{stem}.docx", 1
            while path in used:
                n += 1
                path = f"{folder}/{stem}_{n}.docx"
            used.add(path)
            archive.writestr(path, content)
            for photo_name, photo in _photo_files(record, runtime):
                archive.writestr(f"{path.removesuffix('.docx')}_相片_{photo_name}", photo)
        archive.writestr("00_總表.xlsx", workbook(data, notes))
    out.seek(0)
    counts = {key: len(data[key]) for key in ("summary", "exams", "evaluations", "follow")}
    return _safe(f"{label}_評鑑資料_{start}_{end}.zip"), out, {"area": area, "group": group, "from": start, "to": end, **counts}


def register_review_package_routes(app):
    from teacher_app.learning.routes import _user

    @app.get("/api/progress/review-package.zip")
    def progress_review_package():
        from teacher_app.pgy.template_runtime import PgyTemplateRuntime

        user, denied = _user(app)
        if denied:
            return denied
        try:
            filename, content, detail = build(user, request.args.get("area", "pgy"), request.args.get("group", ""),
                                              request.args.get("from", ""), request.args.get("to", ""),
                                              PgyTemplateRuntime(app.config["STORAGE_PATHS"]))
        except GridError as error:
            return jsonify({"error": str(error)}), error.status
        audit.record_event(actor=user, action="training.review_package.export", target_type="review_package",
                           target_id=f"{detail['area']}:{detail['group']}", group=detail["group"], detail=detail)
        response = send_file(content, mimetype="application/zip", as_attachment=True, download_name=filename)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    return app


__all__ = ["build", "collect", "register_review_package_routes"]
