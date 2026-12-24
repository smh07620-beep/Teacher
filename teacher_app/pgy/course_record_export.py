"""PGY 討論紀錄／實作評核的 Word 輸出（2026-12 改版）。

* 有上傳該類 Word 範本（系統管理 → PGY 評量範本：discussion／dops／mini_cex／ipe）就填入範本，不改版面；
  沒有範本時用內建的簡單表格。
* 範本可用的欄位（大括號）：{name} {empId} {groupName} {courseTitle} {assessmentType}
  {assessmentDate} {evaluator} {evaluatorTitle} {overallScore} {passed} {attempt}
  {comments} {learnerText} {ratings} {learnerConfirmedAt} {teacherSignature}
  {rating1}～{rating6} 第幾項的 1～5 分、{points1}～{points6} 該項換算後的得分（例如 IPE 溝通占 30，4 分＝24）
* {teacherSignature} 會換成臨床教師在帳號設定存的簽名圖；沒有簽名就留白。
* {photos} 會換成這次評核附的相片；範本沒放這個欄位時，匯出壓縮檔會另附相片檔，不動範本版面。
* 品管醫檢師、主任、副主任於紙本親簽：範本上他們的欄位一律保持空白，不填任何東西。

GET /api/pgy/course-records/<id>/word            單筆
GET /api/progress/learner-export.zip?username=   一位學員：每筆一個檔＋送簽封面
GET /api/progress/group-export.zip?area=&group=  篩選中全部學員，每人一個資料夾
"""
from __future__ import annotations

import datetime as dt
import io
import logging
import re
import zipfile
from typing import Any, Iterable, Mapping

from flask import Response, jsonify, request

from teacher_app.common import bulk
from teacher_app.common import db as common_db
from teacher_app.common.auth import has_permission, has_role

LOGGER = logging.getLogger(__name__)
PLACEHOLDER = re.compile(r"\{([A-Za-z][A-Za-z0-9_]*)\}")
SIGNATURE_TOKEN = "{teacherSignature}"
PHOTOS_TOKEN = "{photos}"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class ExportError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _date(value: str) -> str:
    text = str(value or "")
    try:
        when = dt.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(dt.timezone(dt.timedelta(hours=8)))
        return when.strftime("%Y-%m-%d")
    except ValueError:
        return text[:10]


def _account(username: str) -> dict:
    from teacher_app.auth import repository as auth_repository

    return bulk.remember(("export_account", username), lambda: dict(auth_repository.find_user(username) or {}))


def _result_text(record: Mapping[str, Any]) -> str:
    from teacher_app.pgy.course_steps import PASSING_SCORE, fail_reason

    if not record.get("evaluatedAt"):
        return ""
    if record.get("passed"):
        return "達標"
    # 總分達標卻不通過時，表單上要看得出原因。
    return f"未達標（需重評）：{fail_reason(record)}" if int(record.get("score") or 0) >= PASSING_SCORE else "未達標（需重評）"


def record_fields(record: Mapping[str, Any]) -> dict:
    from teacher_app.courses import repository as course_repository
    from teacher_app.learning.page_routes import GROUP_LABELS

    learner = _account(record["learner"])
    teacher = _account(record.get("teacherUsername") or "")
    course = bulk.remember(("export_course", record["courseId"]), lambda: course_repository.get_course(record["courseId"]) or {})
    rows = record.get("ratings") or []
    ratings = "\n".join(f"{r.get('item')}{'（占 %s%%）' % r['weight'] if r.get('weight') else ''}：{r.get('rating')} 分" for r in rows)
    numbered = {f"{field}{n}": "" for n in range(1, 7) for field in ("rating", "points")}
    for n, r in enumerate(rows[:6], 1):
        numbered[f"rating{n}"] = str(r.get("rating") or "")
        numbered[f"points{n}"] = f"{int(r.get('rating') or 0) * float(r.get('weight') or 100 / len(rows)) / 5:.1f}".removesuffix(".0")
    return {
        "name": learner.get("display_name") or learner.get("name") or record["learner"],
        "empId": learner.get("emp_id") or "",
        "groupName": GROUP_LABELS.get(str(course.get("group") or ""), str(course.get("group") or "")),
        "courseTitle": course.get("title") or "",
        "assessmentType": record.get("label") or record.get("kind") or "",
        "assessmentDate": _date(record.get("evaluatedAt") or record.get("createdAt") or ""),
        "evaluator": record.get("teacherName") or teacher.get("display_name") or "",
        "evaluatorTitle": teacher.get("professional_title") or "臨床教師",
        "overallScore": str(record.get("score") if record.get("evaluatedAt") else ""),
        "passed": _result_text(record),
        "attempt": f"第 {record.get('attempt') or 1} 次",
        "comments": record.get("teacherFeedback") or "",
        "learnerText": record.get("learnerText") or "",
        "ratings": ratings,
        "learnerConfirmedAt": _date(record.get("confirmedAt") or ""),
        **numbered,
    }


# ---------- docx 填寫 ----------

def _paragraphs(document) -> Iterable:
    def walk(container):
        for paragraph in container.paragraphs:
            yield paragraph
        for table in container.tables:
            for row in table.rows:
                for cell in row.cells:
                    yield from walk(cell)

    yield from walk(document)
    for section in document.sections:
        for part in (section.header, section.footer):
            yield from walk(part)


def _fill_paragraph(paragraph, fields: Mapping[str, str], signature: bytes | None, photos: Iterable[bytes] = ()) -> None:
    from docx.shared import Cm

    text = "".join(run.text for run in paragraph.runs)
    if "{" not in text:
        return
    if PHOTOS_TOKEN in text:
        for run in paragraph.runs[1:]:
            run._element.getparent().remove(run._element)
        paragraph.runs[0].text = text.replace(PHOTOS_TOKEN, "")
        for photo in photos:
            paragraph.add_run().add_picture(io.BytesIO(photo), height=Cm(5))
        text = paragraph.runs[0].text
    has_signature = SIGNATURE_TOKEN in text
    filled = PLACEHOLDER.sub(lambda m: str(fields.get(m.group(1), m.group(0))) if m.group(0) != SIGNATURE_TOKEN else m.group(0), text)
    if filled == text and not has_signature:
        return
    runs = paragraph.runs
    for run in runs[1:]:
        run._element.getparent().remove(run._element)
    first = runs[0]
    if not has_signature:
        first.text = filled
        return
    before, _, after = filled.partition(SIGNATURE_TOKEN)
    first.text = before
    picture_run = paragraph.add_run()
    if signature:
        picture_run.add_picture(io.BytesIO(signature), height=Cm(1.2))
    if after:
        paragraph.add_run(after)


def fill_docx(template: bytes, fields: Mapping[str, str], signature: bytes | None, photos: Iterable[bytes] = ()) -> bytes:
    import docx

    document = docx.Document(io.BytesIO(template))
    for paragraph in _paragraphs(document):
        _fill_paragraph(paragraph, fields, signature, photos)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def default_docx(fields: Mapping[str, str], signature: bytes | None, photos: Iterable[bytes] = ()) -> bytes:
    import docx
    from docx.shared import Cm

    document = docx.Document()
    document.add_heading(f"{fields['assessmentType']}", level=1)
    rows = [("學員", f"{fields['name']}（{fields['empId']}）"), ("組別", fields["groupName"]), ("教學項目", fields["courseTitle"]),
            ("日期", fields["assessmentDate"]), ("評核次別", fields["attempt"])]
    if fields["learnerText"]:
        rows.append(("學員討論內容與心得" if "IPE" not in fields["assessmentType"] else "學員參與過程與心得反思", fields["learnerText"]))
    if fields["ratings"]:
        rows.append(("各項評分（1～5）", fields["ratings"]))
    rows += [("總分", fields["overallScore"]), ("結果（80 分及格）", fields["passed"]), ("臨床教師意見回饋", fields["comments"]),
             ("學員確認日期", fields["learnerConfirmedAt"])]
    table = document.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    for label, value in rows:
        cells = table.add_row().cells
        cells[0].text = label
        cells[1].text = str(value or "")
    cells = table.add_row().cells
    cells[0].text = f"臨床教師簽名（{fields['evaluator']}）"
    if signature:
        cells[1].paragraphs[0].add_run().add_picture(io.BytesIO(signature), height=Cm(1.2))
    photos = list(photos)
    if photos:
        cells = table.add_row().cells
        cells[0].text = "評核相片"
        for photo in photos:
            cells[1].paragraphs[0].add_run().add_picture(io.BytesIO(photo), height=Cm(5))
    for label in ("品管醫檢師簽章", "主任／副主任簽章"):
        cells = table.add_row().cells
        cells[0].text = label
        cells[1].text = ""
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def _signature_png(username: str) -> bytes | None:
    import base64

    from teacher_app.auth.signature import PREFIX, get_signature

    image = get_signature(username) if username else ""
    return base64.b64decode(image[len(PREFIX):]) if image.startswith(PREFIX) else None


def _template_bytes(kind: str, runtime) -> bytes | None:
    from teacher_app.pgy import assessments

    try:
        row = assessments.get_template(kind)
    except Exception:
        return None
    if not row or not str(row.get("filename") or "").lower().endswith(".docx") or runtime is None:
        return None
    try:
        return runtime.read_bytes(row)
    except Exception:
        return None


def _photo_files(record: Mapping[str, Any], runtime) -> list[tuple[str, bytes]]:
    """This evaluation's photos; an unreadable photo never blocks the paperwork."""
    from teacher_app.pgy import record_photos

    files = []
    for row in record_photos.for_records([record["id"]]).get(record["id"], []) if runtime is not None else []:
        try:
            files.append((row["filename"], runtime.read_bytes(row)))
        except Exception as exc:
            LOGGER.warning("evaluation photo unreadable error_type=%s", type(exc).__name__)
    return files


def record_docx(record: Mapping[str, Any], runtime=None) -> tuple[str, bytes]:
    fields = record_fields(record)
    # 一次輸出很多份時，簽名與範本各讀一次就好。
    teacher = record.get("teacherUsername") or ""
    signature = bulk.remember(("export_signature", teacher), lambda: [_signature_png(teacher)])[0]
    template = bulk.remember(("export_template", record["kind"]), lambda: [_template_bytes(record["kind"], runtime)])[0]
    photos = [content for _name, content in _photo_files(record, runtime)]
    content = fill_docx(template, fields, signature, photos) if template else default_docx(fields, signature, photos)
    status = "" if record.get("passed") or not record.get("evaluatedAt") else "_未達標"
    name = f"{fields['groupName']}_{fields['name']}_{fields['assessmentType']}_{fields['assessmentDate']}{status}.docx"
    return _safe(name), content


def cover_docx(learner_name: str, group_name: str, files: list[str]) -> bytes:
    import docx

    document = docx.Document()
    document.add_heading(f"送簽清單：{group_name} {learner_name}", level=1)
    document.add_paragraph(f"輸出日期：{dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime('%Y-%m-%d')}")
    table = document.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, ("表單", "品管醫檢師", "主任／副主任", "歸檔日期")):
        cell.text = text
    for name in files:
        cells = table.add_row().cells
        cells[0].text = name.rsplit(".", 1)[0]
    document.add_paragraph("品管醫檢師、主任、副主任請於紙本親簽；網站輸出時這些欄位一律留白。")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def _safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", name).strip() or "export.docx"


# ---------- 資料與權限 ----------

def _records_for_learner(username: str) -> list[dict]:
    from teacher_app.pgy import course_steps

    course_steps.ensure_schema()
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        rows = common_db.fetch_all(conn, f"SELECT * FROM pgy_course_records WHERE learner_username={ph} AND evaluated_at <> '' ORDER BY created_at", (username,))
    out = []
    for row in rows:
        record = course_steps._row(row)
        record["teacherUsername"] = row.get("teacher_username") or ""
        out.append(record)
    return out


def _get_record(record_id: str) -> dict:
    from teacher_app.pgy import course_steps

    course_steps.ensure_schema()
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        row = common_db.fetch_one(conn, f"SELECT * FROM pgy_course_records WHERE id={ph}", (record_id,))
    if not row:
        raise ExportError("找不到這筆紀錄。", 404)
    record = course_steps._row(row)
    record["teacherUsername"] = row.get("teacher_username") or ""
    return record


def _may_export(user: Mapping[str, Any], learner_username: str) -> bool:
    from teacher_app.common import scope

    if user.get("username") == learner_username:
        return True
    if has_permission(user, "student.view_all"):
        return True
    if any(has_role(user, role) for role in ("clinical_teacher", "group_leader")):
        learner = _account(learner_username)
        own = scope.normalize_group(user.get("preferredGroup") or user.get("preferred_group"))
        return bool(own) and own == scope.normalize_group(learner.get("preferred_group"))
    return False


def learner_zip(learner_username: str, runtime, *, folder: str = "") -> tuple[str, list[tuple[str, bytes]]]:
    from teacher_app.learning.page_routes import GROUP_LABELS

    account = _account(learner_username)
    name = account.get("display_name") or learner_username
    group_name = GROUP_LABELS.get(str(account.get("preferred_group") or ""), str(account.get("preferred_group") or ""))
    folder = folder or _safe(f"{group_name}_{name}")
    records = _records_for_learner(learner_username)
    files = [record_docx(record, runtime) for record in records]
    entries = [(f"{folder}/{filename}", content) for filename, content in files]
    for record, (filename, _content) in zip(records, files):
        for photo_name, photo in _photo_files(record, runtime):
            entries.append((f"{folder}/相片/{filename[:-5]}_第{record['attempt']}次_{photo_name}", photo))
    entries.append((f"{folder}/00_送簽清單.docx", cover_docx(name, group_name, [f for f, _ in files])))
    return folder, entries


def _zip(entries: list[tuple[str, bytes]]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, content in entries:
            archive.writestr(path, content)
    return out.getvalue()


def _download(content: bytes, filename: str, mimetype: str) -> Response:
    from urllib.parse import quote

    return Response(content, mimetype=mimetype, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})


def register_course_record_export(app, *, template_runtime=None):
    from teacher_app.learning.routes import _user

    def runtime():
        if template_runtime is not None:
            return template_runtime
        try:
            from teacher_app.pgy.template_runtime import PgyTemplateRuntime

            return PgyTemplateRuntime(app.config["STORAGE_PATHS"])
        except Exception:
            return None

    def guarded(fn, name):
        def view(**kwargs):
            user, denied = _user(app)
            if denied:
                return denied
            try:
                return fn(user, **kwargs)
            except ExportError as error:
                return jsonify({"error": str(error)}), error.status
        view.__name__ = name
        return view

    def one(user, record_id):
        record = _get_record(str(record_id))
        if not _may_export(user, record["learner"]):
            raise ExportError("權限不足。", 403)
        if not record.get("evaluatedAt"):
            raise ExportError("這筆還沒評核，無法輸出。", 409)
        filename, content = record_docx(record, runtime())
        return _download(content, filename, DOCX_MIME)

    def learner(user):
        username = str(request.args.get("username") or "")
        if not username or not _may_export(user, username):
            raise ExportError("權限不足。", 403)
        folder, entries = learner_zip(username, runtime())
        return _download(_zip(entries), f"{folder}.zip", "application/zip")

    def group(user):
        from teacher_app.learning.progress_grid import GridError, grid

        try:
            data = grid(user, request.args.get("area", "pgy"), request.args.get("group", ""))
        except GridError as error:
            raise ExportError(str(error), error.status)
        only_problems = request.args.get("problems") == "1"
        entries: list[tuple[str, bytes]] = []
        rt = runtime()
        for row in data["rows"]:
            if only_problems and not row["problem"]:
                continue
            entries.extend(learner_zip(row["username"], rt)[1])
        if not entries:
            raise ExportError("篩選中的學員還沒有可輸出的評核紀錄。", 404)
        return _download(_zip(entries), _safe(f"{data['groupLabel']}_評核紀錄.zip"), "application/zip")

    app.add_url_rule("/api/pgy/course-records/<record_id>/word", view_func=guarded(one, "pgy_course_record_word"), methods=["GET"])
    app.add_url_rule("/api/progress/learner-export.zip", view_func=guarded(learner, "progress_learner_export"), methods=["GET"])
    app.add_url_rule("/api/progress/group-export.zip", view_func=guarded(group, "progress_group_export"), methods=["GET"])
    return app
