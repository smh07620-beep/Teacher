"""Narration companions are stored as material rows but are not learning items.

AI/teacher narration hangs on its source material and plays inside it, so it
must never be counted as a separate course material for progress, completion,
to-do lists or tracking.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

NARRATION_KINDS = {"ai_narration", "teacher_narration"}


def is_narration_companion(item: Mapping[str, Any]) -> bool:
    meta = item.get("storageMeta") or {}
    if not isinstance(meta, Mapping):
        return False
    return meta.get("mediaKind") in NARRATION_KINDS and bool(str(meta.get("sourceMaterialId") or "").strip())


def learning_items(items: Iterable[Mapping[str, Any]]) -> list:
    return [item for item in items if not is_narration_companion(item)]
