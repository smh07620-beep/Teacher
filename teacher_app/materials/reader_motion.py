"""教材動畫播放的版面分析（2026-12-22）。

閱讀器要「重點逐條出現」，需要知道每一頁上文字與圖片各在哪裡。這裡直接分析已轉好的頁面圖片，
所以既有教材、PowerPoint、PDF、Word、AI 投影片都適用，老師不用重傳，Worker 也不用更新。

* 只有「單一底色上的內容」才會列入；漸層、滿版照片等無法確定的頁面不做動畫，照原樣顯示。
* 結果只是座標與底色，每份教材每個版本算一次，存在 material_motion_layouts（可重算，不備份）。

GET /api/materials/<id>/motion     {"ready": bool, "pages": [[{x,y,w,h,c,k}, ...], ...]}
GET /api/materials/<id>/narration-captions   AI 語音逐張字幕 {"cues": [{start,end,text}]}
"""
from __future__ import annotations

import datetime as dt
import io
import json
import logging
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Mapping

from flask import jsonify

from teacher_app.common import db as common_db

LOGGER = logging.getLogger(__name__)
RULES = 1  # 規則改變時加一，舊結果自動重算
WORK_WIDTH = 400
MAX_PAGES = 150
MAX_ITEMS = 14
TOLERANCE = 30
_ready: set[str] = set()
_pending: set[str] = set()
_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reader-motion")


def _key() -> str:
    return os.environ.get("DATABASE_URL") or os.environ.get("TEACHER_SQLITE_PATH") or "default"


def ensure_schema() -> None:
    if _key() in _ready:
        return
    with common_db.transaction() as (conn, _kind):
        conn.execute("""CREATE TABLE IF NOT EXISTS material_motion_layouts (
            material_id TEXT PRIMARY KEY, version_key TEXT NOT NULL, layout TEXT NOT NULL, created_at TEXT NOT NULL)""")
    _ready.add(_key())


# ---------- 單頁分析（只用 Pillow） ----------

def _dominant(image) -> tuple[tuple[int, int, int], float]:
    """Most common colour of a region and the share of pixels close to it."""
    small = image.copy()
    small.thumbnail((120, 120))
    colours = small.quantize(16).convert("RGB").getcolors(120 * 120) or [(1, (255, 255, 255))]
    colour = max(colours)[1]
    mask = _ink(small, colour)
    share = 1 - mask.histogram()[255] / max(1, small.width * small.height)
    return colour, share


def _ink(image, background):
    """255 where a pixel clearly differs from the background, else 0."""
    from PIL import Image, ImageChops

    diff = ImageChops.difference(image, Image.new("RGB", image.size, background))
    red, green, blue = diff.split()
    return ImageChops.lighter(ImageChops.lighter(red, green), blue).point(lambda v: 255 if v > TOLERANCE else 0)


def _runs(mask, axis: int, gap: int) -> list[tuple[int, int]]:
    """Ink runs along one axis, split wherever at least ``gap`` empty lines appear."""
    from PIL import Image

    length = mask.height if axis else mask.width
    # Any ink in a line must survive the averaging, so scan with a max filter in strips.
    line = mask.resize((1, length) if axis else (length, 1), Image.BOX, reducing_gap=None).tobytes()
    runs: list[list[int]] = []
    for index, value in enumerate(line):
        if not value:
            continue
        if runs and index - runs[-1][1] < gap:
            runs[-1][1] = index + 1
        else:
            runs.append([index, index + 1])
    return [(a, b) for a, b in runs]


def _flow_steps(runs: list[tuple[int, int]], width: int) -> list[tuple[int, int]]:
    steps: list[tuple[int, int]] = []
    start = None
    for a, b in runs:
        start = a if start is None else start
        if b - a < width * 0.05:
            continue  # 箭頭：留給下一個方塊一起出現
        steps.append((start, b))
        start = None
    if start is not None or not 2 <= len(steps) <= 8 or min(b - a for a, b in steps) < width * 0.09:
        return []
    return steps


def _clean_edge(mask) -> bool:
    """A real card has nothing but its own colour along the inside edge."""
    w, h = mask.size
    edges = [mask.crop(box) for box in ((0, 0, w, 1), (0, h - 1, w, h), (0, 0, 1, h), (w - 1, 0, w, h))]
    return sum(edge.histogram()[255] for edge in edges) <= 0.02 * 2 * (w + h)


def _cut(image, mask, box, background, size, depth=0) -> list[dict]:
    left, top, right, bottom = box
    region = mask.crop(box)
    bounds = region.getbbox()
    if not bounds:
        return []
    box = (left + bounds[0], top + bounds[1], left + bounds[2], top + bounds[3])
    left, top, right, bottom = box
    region = mask.crop(box)
    width, height = size
    columns = _runs(region, 0, max(4, round(width * 0.04)))
    rows = _runs(region, 1, max(3, round(height * 0.012)))
    out: list[dict] = []
    # 左右兩欄都夠高時先分欄，才會「左欄講完再講右欄」。
    if len(columns) > 1 and bottom - top > height * 0.3 and all(
        (lambda b: b and b[3] - b[1] > height * 0.22)(region.crop((a, 0, b, region.height)).getbbox()) for a, b in columns
    ):
        for a, b in columns:
            out += _cut(image, mask, (left + a, top, left + b, bottom), background, size, depth)
        return out
    if len(rows) > 1:
        split = rows[0][1]
        out += _cut(image, mask, (left, top, right, top + split), background, size, depth)
        return out + _cut(image, mask, (left, top + rows[1][0], right, bottom), background, size, depth)
    if len(columns) > 1:
        for a, b in columns:
            out += _cut(image, mask, (left + a, top, left + b, bottom), background, size, depth)
        return out
    # 橫向流程圖：方塊之間只隔著小箭頭，間距比分欄小；箭頭併到它指向的那一格。
    if bottom - top > height * 0.09 and right - left > width * 0.4:
        steps = _flow_steps(_runs(region, 0, 3), width)
        if steps:
            for a, b in steps:
                out += [{"box": (left + a, top, left + b, bottom), "colour": background, "kind": "text"}]
            return out
    # 一整塊：若是有底色的卡片，改看卡片裡面的內容。
    area = (right - left) * (bottom - top) / (width * height)
    if depth < 2 and area > 0.1 and right - left > 24 and bottom - top > 16:
        inner = (left + 4, top + 4, right - 4, bottom - 4)
        crop = image.crop(inner)
        colour, share = _dominant(crop)
        if share > 0.5 and _clean_edge(_ink(crop, colour)):
            from PIL import Image

            inner_mask = Image.new("L", image.size, 0)
            inner_mask.paste(_ink(crop, colour), inner[:2])
            parts = _cut(image, inner_mask, inner, colour, size, depth + 1)
            if len(parts) > 1:
                return parts
    kind = "image" if (right - left) > width * 0.18 and (bottom - top) > height * 0.2 else "text"
    return [{"box": box, "colour": background, "kind": kind}]


def analyse_page(raw: bytes) -> list[dict]:
    """Ordered content blocks of one page image; [] when the page should stay static."""
    from PIL import Image

    with Image.open(io.BytesIO(raw)) as source:
        image = source.convert("RGB")
    height = max(1, round(image.height * WORK_WIDTH / image.width))
    image = image.resize((WORK_WIDTH, height), Image.LANCZOS)
    background, share = _dominant(image)
    if share < 0.35:
        return []
    size = (WORK_WIDTH, height)
    blocks = _cut(image, _ink(image, background), (0, 0, WORK_WIDTH, height), background, size)
    items = []
    for index, block in enumerate(blocks):
        left, top, right, bottom = block["box"]
        if index == 0 and top < height * 0.3:
            continue  # 標題一開始就看得到
        if top > height * 0.92 or (right - left) * (bottom - top) < WORK_WIDTH * height * 0.0006:
            continue  # 頁碼、頁尾、小裝飾不蓋
        if bottom < height * 0.12:
            continue  # 頁首的標誌或章節名稱
        items.append(block)
    # 太瑣碎（例如大表格）逐格出現反而干擾，改成照原樣顯示。
    if not 2 <= len(items) <= MAX_ITEMS:
        return []
    out = []
    for block in items:
        left, top, right, bottom = block["box"]
        left, top, right, bottom = max(0, left - 1), max(0, top - 1), min(WORK_WIDTH, right + 1), min(height, bottom + 1)
        out.append({
            "x": round(left / WORK_WIDTH, 4), "y": round(top / height, 4),
            "w": round((right - left) / WORK_WIDTH, 4), "h": round((bottom - top) / height, 4),
            "c": "#%02x%02x%02x" % block["colour"], "k": block["kind"],
        })
    return out


# ---------- 教材層 ----------

def version_key(entry: Mapping[str, Any]) -> str:
    return f"{RULES}:{int(entry.get('currentVersion') or 1)}:{entry.get('slidesPrefix') or ''}:{int(entry.get('pageCount') or 0)}"


def supported(entry: Mapping[str, Any]) -> bool:
    return (
        str(entry.get("viewerMode") or "slides") == "slides"
        and 0 < int(entry.get("pageCount") or 0) <= MAX_PAGES
        and str(entry.get("storageBackend") or "local") in {"r2", "local"}
    )


def _page_name(entry: Mapping[str, Any], page: int) -> str:
    meta = entry.get("storageMeta") or {}
    if meta.get("slideMedium"):
        return f"slide-{page:02d}.m.{meta['slideMedium']}"
    return f"slide-{page:02d}.{str(entry.get('slideFormat') or meta.get('slideFormat') or 'png').lower()}"


def _page_reader(entry: Mapping[str, Any], paths):
    if str(entry.get("storageBackend") or "local") == "r2":
        from teacher_app.storage import providers

        client = providers.r2_client()
        prefix = entry.get("slidesPrefix") or f"materials/{entry['id']}/slides"
        return lambda page: client.get_object(Bucket=providers.R2_BUCKET_NAME, Key=f"{prefix}/{_page_name(entry, page)}")["Body"].read()
    folder = Path(paths.uploaded_slides_dir) / str(entry["id"])
    return lambda page: (folder / _page_name(entry, page)).read_bytes()


def load(entry: Mapping[str, Any]) -> list | None:
    ensure_schema()
    with common_db.read_connection() as (conn, kind):
        row = common_db.fetch_one(
            conn, f"SELECT version_key, layout FROM material_motion_layouts WHERE material_id={common_db.placeholder(kind)}", (entry["id"],))
    if not row or row["version_key"] != version_key(entry):
        return None
    return json.loads(row["layout"])


def compute(entry: Mapping[str, Any], paths) -> list:
    read = _page_reader(entry, paths)
    pages = []
    for page in range(1, int(entry["pageCount"]) + 1):
        try:
            pages.append(analyse_page(read(page)))
        except Exception as exc:
            LOGGER.info("reader motion page skipped page=%s error_type=%s", page, type(exc).__name__)
            pages.append([])
    ensure_schema()
    with common_db.transaction() as (conn, kind):
        ph = common_db.placeholder(kind)
        conn.execute(
            f"INSERT INTO material_motion_layouts(material_id,version_key,layout,created_at) VALUES({ph},{ph},{ph},{ph}) "
            "ON CONFLICT (material_id) DO UPDATE SET version_key=excluded.version_key,layout=excluded.layout,created_at=excluded.created_at",
            (entry["id"], version_key(entry), json.dumps(pages, separators=(",", ":")), dt.datetime.now(dt.timezone.utc).isoformat()),
        )
    return pages


def _schedule(entry: Mapping[str, Any], paths) -> None:
    marker = f"{entry['id']}|{version_key(entry)}"
    with _lock:
        if marker in _pending:
            return
        _pending.add(marker)

    def job():
        try:
            compute(entry, paths)
        except Exception as exc:
            LOGGER.warning("reader motion analysis failed error_type=%s", type(exc).__name__)
        finally:
            with _lock:
                _pending.discard(marker)

    _pool.submit(job)


# ---------- AI 語音字幕 ----------

_SENTENCE = re.compile(r"[^。！？!?；;，,、：:]+[。！？!?；;，,、：:]*")


def _caption_lines(text: str, limit: int = 26) -> list[str]:
    lines: list[str] = []
    for part in _SENTENCE.findall(text):
        # 標點處可以合併成一行；太長沒有標點的句子才硬切。
        if lines and len(lines[-1]) + len(part) <= limit and lines[-1][-1] not in "。！？!?":
            lines[-1] += part
            continue
        lines += [part[i:i + limit] for i in range(0, len(part), limit)]
    return [line.strip() for line in lines if line.strip()]


def caption_cues(plan: list[str], segments: list[Mapping[str, Any]]) -> list[dict]:
    """Spread each page's sentences over that page's own voice segment."""
    cues = []
    for segment in segments:
        page, start, end = int(segment.get("page", -1)), int(segment.get("startMs", 0)), int(segment.get("endMs", 0))
        lines = _caption_lines(plan[page]) if 0 <= page < len(plan) else []
        total = sum(len(line) for line in lines)
        if not total or end <= start:
            continue
        cursor = float(start)
        for line in lines:
            finish = cursor + (end - start) * len(line) / total
            cues.append({"start": round(cursor / 1000, 2), "end": round(finish / 1000, 2), "text": line})
            cursor = finish
    return cues


def narration_captions(entry: Mapping[str, Any], materials: list[Mapping[str, Any]]) -> list[dict]:
    from teacher_app.materials import media_audio_runtime, media_script_repository

    voices = [
        item for item in materials
        if (item.get("storageMeta") or {}).get("mediaKind") in {"ai_narration", "teacher_narration"}
        and str((item.get("storageMeta") or {}).get("sourceMaterialId") or "") == str(entry["id"])
    ]
    if not voices:
        return []
    voice = max(voices, key=lambda item: str(item.get("dateAdded") or ""))
    meta = voice["storageMeta"]
    if meta.get("mediaKind") != "ai_narration" or not meta.get("segments"):
        return []
    if int(meta.get("sourceVersion") or 1) != int(entry.get("currentVersion") or 1):
        return []
    script = media_script_repository.get_script(str(meta.get("sourceScriptId") or ""))
    # 講稿在語音產生後又改過，字幕會和聲音不同，寧可不顯示。
    if not script or str(script.get("approvedAt") or "") != str(meta.get("teacherApprovedAt") or ""):
        return []
    plan = media_audio_runtime._segment_plan(script, dict(entry)) or []
    return caption_cues(plan, meta["segments"])


def register_reader_motion_routes(app):
    from teacher_app.learning import access as learning_access
    from teacher_app.learning.routes import _user
    from teacher_app.materials import repository

    def material(material_id):
        user, denied = _user(app)
        if denied:
            return None, denied
        entry = repository.get_material(str(material_id))
        if not entry or not entry.get("active") or not learning_access.can_access_learning_item(user, entry):
            return None, (jsonify({"error": "找不到教材。"}), 404)
        return entry, None

    @app.get("/api/materials/<material_id>/motion")
    def material_motion(material_id):
        entry, denied = material(material_id)
        if denied:
            return denied
        if not supported(entry):
            return jsonify({"ready": True, "pages": []})
        pages = load(entry)
        if pages is None:
            _schedule(entry, app.config["STORAGE_PATHS"])
            return jsonify({"ready": False, "pages": []}), 202
        return jsonify({"ready": True, "pages": pages})

    @app.get("/api/materials/<material_id>/narration-captions")
    def material_narration_captions(material_id):
        entry, denied = material(material_id)
        if denied:
            return denied
        try:
            cues = narration_captions(entry, repository.list_uploaded_materials(include_inactive=False))
        except Exception as exc:
            LOGGER.warning("narration captions unavailable error_type=%s", type(exc).__name__)
            cues = []
        return jsonify({"cues": cues})

    return app
