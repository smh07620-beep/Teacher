"""PGY 訓練計畫年度版本（2026-12 改版）。

每年在「系統管理 → 訓練計畫」上傳一次計畫表（Word .docx）→ 系統解析成要項表
→ 人可直接改 → 看與目前啟用版的差異 → 先存草稿或確認啟用。舊版永久保留。

計畫表格式（羅東聖母醫院檢驗科）：每個訓練階段是三張表
  1. 表頭表：訓練課程名稱／各訓練階段名稱／訓練所需時數／評量方式（■ 勾選）
  2. 要項表：週數｜訓練要項｜教學內容及教材｜教學活動及方法｜訓練目標｜負責教師｜預計訓練時間｜教學與考核紀錄
  3. 簽核表（課程規劃負責教師／品管醫檢師／主任）——紙本親簽，這裡不解析。

每個要項依「教學與考核紀錄」欄判斷要做的步驟：討論紀錄、DOPS、mini-CEX、跨領域（IPE）。

API（教學管理者）
  GET  /api/training-plans                列出版本
  POST /api/training-plans                上傳 .docx（multipart file，年度 year）→ 草稿
  GET  /api/training-plans/<id>           版本內容＋與啟用版差異
  PUT  /api/training-plans/<id>           修正要項（草稿才可改）
  POST /api/training-plans/<id>/activate  啟用（原啟用版改為已封存，保留）
  GET  /api/training-plans/active/items   精靈用：目前啟用版要項（老師可讀）
"""
from __future__ import annotations

import datetime as dt
import io
import json
import re
import uuid
import zipfile
from typing import Any, Mapping
from xml.etree import ElementTree as ET

from flask import jsonify, request

from teacher_app.common import db as common_db
from teacher_app.common.auth import has_permission

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_UPLOAD = 15 * 1024 * 1024
STEP_PATTERNS = (("discussion", re.compile(r"討論紀錄|教學討論")), ("dops", re.compile(r"DOPS", re.I)), ("mini_cex", re.compile(r"mini[\s-]*CEX", re.I)),
                 ("ipe", re.compile(r"(?<![A-Za-z])IPE(?![A-Za-z])|跨領域", re.I)))
_ready: set[str] = set()


def _db_key() -> str:
    import os

    return os.environ.get("DATABASE_URL") or os.environ.get("TEACHER_SQLITE_PATH") or "default"


class PlanError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


# ---------- 解析 ----------

def _cell_text(cell) -> str:
    lines = []
    for paragraph in cell.iter(f"{W}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{W}t"))
        if text.strip():
            lines.append(text.strip())
    return "\n".join(lines)


def _tables(data: bytes) -> list[list[list[str]]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError):
        raise PlanError("檔案不是 Word（.docx）格式，請另存為 .docx 再上傳。")
    root = ET.fromstring(xml)
    body = root.find(f"{W}body")
    tables = []
    for table in (body if body is not None else []):
        if table.tag != f"{W}tbl":
            continue
        rows = []
        for row in table.findall(f"{W}tr"):
            rows.append([_cell_text(cell) for cell in row.findall(f"{W}tc")])
        tables.append(rows)
    return tables


def _checked(text: str) -> list[str]:
    return [m.strip() for m in re.findall(r"■\s*([^■□\n]+?)(?=\s*[■□]|$)", text or "")]


def steps_from_record(text: str) -> list[str]:
    return [kind for kind, pattern in STEP_PATTERNS if pattern.search(text or "")]


def parse_plan(data: bytes) -> dict:
    tables = _tables(data)
    stages: list[dict] = []
    current: dict | None = None
    for rows in tables:
        if not rows:
            continue
        first = rows[0][0] if rows[0] else ""
        if first.startswith("訓練課程名稱"):
            info = {r[0]: r for r in rows if r}
            stage_row = info.get("各訓練階段名稱") or ["", "", "", ""]
            assess_row = info.get("評量方式") or ["", ""]
            current = {
                "program": (rows[0][1] if len(rows[0]) > 1 else "").strip(),
                "stage": (stage_row[1] if len(stage_row) > 1 else "").replace("\n", "").strip(),
                "duration": (stage_row[3] if len(stage_row) > 3 else "").strip(),
                "assessments": _checked(assess_row[1] if len(assess_row) > 1 else ""),
                "items": [],
            }
            stages.append(current)
        elif first.startswith("週數") and current is not None:
            header = rows[0]
            col = {name: index for index, name in enumerate(header)}
            get = lambda row, name: (row[col[name]] if name in col and col[name] < len(row) else "").strip()
            for row in rows[1:]:
                name = get(row, "訓練要項").replace("\n", "")
                if not name:
                    continue
                record = get(row, "教學與考核紀錄")
                current["items"].append({
                    "name": name,
                    "materials": get(row, "教學內容及教材"),
                    "method": get(row, "教學活動及方法"),
                    "goal": get(row, "訓練目標"),
                    "teacher": get(row, "負責教師").replace("\n", "／"),
                    "record": record,
                    "steps": steps_from_record(record),
                })
    stages = [s for s in stages if s["stage"]]
    if not stages:
        raise PlanError("看不出計畫表格式：找不到「訓練課程名稱／各訓練階段名稱」與「週數｜訓練要項」表格。")
    for stage in stages:
        for index, item in enumerate(stage["items"]):
            item["key"] = f"{stage['stage']}::{item['name']}"
            item["order"] = index + 1
    return {"stages": stages}


# ---------- 差異 ----------

def diff(old: Mapping[str, Any] | None, new: Mapping[str, Any]) -> dict:
    def index(plan):
        out = {}
        for stage in (plan or {}).get("stages", []):
            for item in stage.get("items", []):
                out[item["key"]] = item
        return out

    before, after = index(old), index(new)
    changed = []
    for key in before.keys() & after.keys():
        fields = [f for f in ("materials", "method", "goal", "teacher", "steps") if before[key].get(f) != after[key].get(f)]
        if fields:
            changed.append({"key": key, "fields": fields})
    return {
        "added": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "changed": sorted(changed, key=lambda c: c["key"]),
        "hasBase": old is not None,
    }


# ---------- 資料 ----------

def ensure_schema() -> None:
    if _db_key() in _ready:
        return
    with common_db.transaction() as (conn, _kind):
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pgy_training_plans (
                id TEXT PRIMARY KEY, year TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'draft', content TEXT NOT NULL DEFAULT '{}',
                source_name TEXT NOT NULL DEFAULT '', created_by TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL, activated_at TEXT NOT NULL DEFAULT ''
            )
        """)
    _ready.add(_db_key())


def _row(row) -> dict | None:
    if not row:
        return None
    data = dict(row)
    try:
        content = json.loads(data.get("content") or "{}")
    except (TypeError, ValueError):
        content = {}
    items = sum(len(s.get("items", [])) for s in content.get("stages", []))
    return {
        "id": data["id"], "year": data["year"], "title": data.get("title") or "", "status": data["status"],
        "sourceName": data.get("source_name") or "", "createdBy": data.get("created_by") or "",
        "createdAt": data.get("created_at") or "", "activatedAt": data.get("activated_at") or "",
        "stageCount": len(content.get("stages", [])), "itemCount": items, "content": content,
    }


def list_plans() -> list[dict]:
    ensure_schema()
    with common_db.read_connection() as (conn, _kind):
        rows = common_db.fetch_all(conn, "SELECT * FROM pgy_training_plans ORDER BY year DESC, created_at DESC")
    out = []
    for row in rows:
        plan = _row(row)
        plan.pop("content", None)
        out.append(plan)
    return out


def get_plan(plan_id: str) -> dict | None:
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        return _row(common_db.fetch_one(conn, f"SELECT * FROM pgy_training_plans WHERE id={ph}", (plan_id,)))


def active_plan() -> dict | None:
    ensure_schema()
    with common_db.read_connection() as (conn, _kind):
        return _row(common_db.fetch_one(conn, "SELECT * FROM pgy_training_plans WHERE status='active' ORDER BY activated_at DESC"))


def _manager(user) -> None:
    if not has_permission(user, "education.cross_group.manage"):
        raise PlanError("權限不足：訓練計畫由教學管理者維護。", 403)


def _audit(user, action: str, plan_id: str, after: Mapping[str, Any]) -> None:
    try:
        from teacher_app.common import audit

        audit.record_event(actor=user, action=action, target_type="pgy_training_plan", target_id=plan_id, after=dict(after))
    except Exception:
        pass


def upload(user, *, year: str, filename: str, data: bytes) -> dict:
    _manager(user)
    year = re.sub(r"[^0-9]", "", str(year or ""))[:4]
    if not year:
        raise PlanError("請填年度（例如 2026 或 115）。")
    if not data or len(data) > MAX_UPLOAD:
        raise PlanError("請上傳 15MB 以內的 .docx 計畫表。")
    content = parse_plan(data)
    ensure_schema()
    plan_id = uuid.uuid4().hex
    title = content["stages"][0].get("program") or "訓練計畫"
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute(
            f"INSERT INTO pgy_training_plans(id,year,title,status,content,source_name,created_by,created_at) VALUES({ph},{ph},{ph},'draft',{ph},{ph},{ph},{ph})",
            (plan_id, year, title, json.dumps(content, ensure_ascii=False), str(filename or "")[:200], str(user.get("username") or ""), _now()),
        )
    _audit(user, "pgy.training_plan.upload", plan_id, {"year": year})
    return detail(user, plan_id)


def detail(user, plan_id: str) -> dict:
    _manager(user)
    plan = get_plan(plan_id)
    if not plan:
        raise PlanError("找不到這個版本。", 404)
    base = active_plan()
    plan["diff"] = diff(base["content"] if base and base["id"] != plan_id else None, plan["content"])
    plan["baseYear"] = base["year"] if base and base["id"] != plan_id else ""
    return plan


def save(user, plan_id: str, content: Mapping[str, Any]) -> dict:
    _manager(user)
    plan = get_plan(plan_id)
    if not plan:
        raise PlanError("找不到這個版本。", 404)
    if plan["status"] != "draft":
        raise PlanError("已啟用或封存的版本不能直接修改；請上傳新版本。", 409)
    stages = []
    for stage in (content or {}).get("stages", []) if isinstance(content, Mapping) else []:
        name = str(stage.get("stage") or "").strip()[:200]
        if not name:
            continue
        items = []
        for index, item in enumerate(stage.get("items", []) or []):
            item_name = str(item.get("name") or "").strip()[:300]
            if not item_name:
                continue
            steps = [k for k, _pattern in STEP_PATTERNS if k in (item.get("steps") or [])]
            items.append({
                "name": item_name, "materials": str(item.get("materials") or "")[:2000], "method": str(item.get("method") or "")[:2000],
                "goal": str(item.get("goal") or "")[:2000], "teacher": str(item.get("teacher") or "")[:200],
                "record": str(item.get("record") or "")[:2000], "steps": steps, "key": f"{name}::{item_name}", "order": index + 1,
            })
        stages.append({"program": str(stage.get("program") or "")[:200], "stage": name, "duration": str(stage.get("duration") or "")[:50],
                       "assessments": [str(a)[:50] for a in stage.get("assessments", []) or []][:10], "items": items})
    if not stages:
        raise PlanError("至少要有一個訓練階段。")
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute(f"UPDATE pgy_training_plans SET content={ph} WHERE id={ph}", (json.dumps({"stages": stages}, ensure_ascii=False), plan_id))
    _audit(user, "pgy.training_plan.edit", plan_id, {"stages": len(stages)})
    return detail(user, plan_id)


def activate(user, plan_id: str) -> dict:
    _manager(user)
    plan = get_plan(plan_id)
    if not plan:
        raise PlanError("找不到這個版本。", 404)
    if plan["status"] == "active":
        return detail(user, plan_id)
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute("UPDATE pgy_training_plans SET status='archived' WHERE status='active'")
        conn.execute(f"UPDATE pgy_training_plans SET status='active',activated_at={ph} WHERE id={ph}", (_now(), plan_id))
    _audit(user, "pgy.training_plan.activate", plan_id, {"year": plan["year"]})
    return detail(user, plan_id)


def active_items(user) -> dict:
    if not (has_permission(user, "course.edit") or has_permission(user, "course.manage")):
        raise PlanError("權限不足。", 403)
    plan = active_plan()
    if not plan:
        return {"plan": None, "stages": []}
    return {"plan": {"id": plan["id"], "year": plan["year"], "title": plan["title"]}, "stages": plan["content"].get("stages", [])}


def register_training_plan_routes(app):
    from teacher_app.learning.routes import _user

    def guarded(fn, name):
        def view(**kwargs):
            user, denied = _user(app)
            if denied:
                return denied
            try:
                return jsonify(fn(user, **kwargs))
            except PlanError as error:
                return jsonify({"error": str(error)}), error.status
        view.__name__ = name
        return view

    def plans(user):
        if request.method == "POST":
            file = request.files.get("file")
            if not file:
                raise PlanError("請選擇計畫表檔案（.docx）。")
            return upload(user, year=request.form.get("year", ""), filename=file.filename or "", data=file.read(MAX_UPLOAD + 1))
        _manager(user)
        return {"plans": list_plans()}

    def one(user, plan_id):
        if request.method == "PUT":
            return save(user, plan_id, (request.get_json(silent=True) or {}).get("content") or {})
        return detail(user, plan_id)

    def do_activate(user, plan_id):
        return activate(user, plan_id)

    app.add_url_rule("/api/training-plans", view_func=guarded(plans, "training_plans"), methods=["GET", "POST"])
    app.add_url_rule("/api/training-plans/active/items", view_func=guarded(lambda user: active_items(user), "training_plan_active_items"), methods=["GET"])
    app.add_url_rule("/api/training-plans/<plan_id>", view_func=guarded(one, "training_plan_one"), methods=["GET", "PUT"])
    app.add_url_rule("/api/training-plans/<plan_id>/activate", view_func=guarded(do_activate, "training_plan_activate"), methods=["POST"])
    return app
