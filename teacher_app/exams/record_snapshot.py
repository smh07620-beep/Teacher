"""Staff-only export detail for exam records (2026-11-12).

``exam_records.answers_detail`` deliberately keeps only the question stem, the
learner's answer and right/wrong, because the same rows are echoed back to
learners.  The Word export for assessment paperwork also needs the options and
the answer key.  Those live in the immutable question snapshot that was frozen
when the attempt started (``exam_attempts.questions_json``), and every record
is linked to its attempt through ``exam_attempts.record_id``.

This module reads that snapshot at export time and attaches ``options`` and
``correctAnswer`` to each answer detail.  Nothing is written to the database,
so records made before this change are completed too.  Call it only from
staff-only routes.
"""
from __future__ import annotations

import json
from typing import Any, Mapping

from teacher_app.common import db as common_db

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_CHUNK = 200


def _option_text(option: Any) -> str:
    if isinstance(option, Mapping):
        return str(option.get("text") or option.get("label") or "").strip()
    return str(option if option is not None else "").strip()


def option_texts(question: Mapping[str, Any]) -> list[str]:
    """Options in the teacher's original order (the snapshot never stores them shuffled)."""
    if str(question.get("questionType") or "choice") not in {"choice", "multi", "true_false"}:
        return []
    options = question.get("options")
    return [_option_text(o) for o in options] if isinstance(options, list) else []


def _indices(value: Any) -> list[int]:
    result: list[int] = []
    for item in value if isinstance(value, list) else []:
        try:
            index = int(item)
        except (TypeError, ValueError):
            continue
        if index not in result:
            result.append(index)
    return sorted(result)


def correct_answer_text(question: Mapping[str, Any]) -> str:
    """The answer key written the same way the learner's answer is written."""
    qtype = str(question.get("questionType") or "choice")
    config = question.get("answerConfig") if isinstance(question.get("answerConfig"), Mapping) else {}
    options = option_texts(question)
    if qtype == "multi":
        return "、".join(_lettered(i, options) for i in _indices(config.get("correctIndices")) if 0 <= i < len(LETTERS))
    if qtype == "fill":
        return "、".join(str(a).strip() for a in (config.get("acceptedAnswers") or []) if str(a).strip())
    if qtype in {"choice", "true_false"}:
        try:
            index = int(question.get("correct"))
        except (TypeError, ValueError):
            return ""
        if qtype == "true_false":
            return options[index] if 0 <= index < len(options) else ""
        return _lettered(index, options) if 0 <= index < len(LETTERS) else ""
    return ""


def _lettered(index: int, options: list[str]) -> str:
    """'B. 乙' so a reviewer reading paper can check the key without the option list."""
    letter = LETTERS[index]
    return f"{letter}. {options[index]}" if 0 <= index < len(options) and options[index] else letter


def _stem(value: Any) -> str:
    return " ".join(str(value or "").split())


def _same_stem(detail: Mapping[str, Any], question: Mapping[str, Any]) -> bool:
    # Whitespace/line-break differences must not drop the key from the paperwork.
    return _stem(detail.get("questionText")) == _stem(str(question.get("question") or "").strip()[:5000])


def attach_question_details(records: list[dict], questions_by_record: Mapping[str, list[dict]]) -> list[dict]:
    """Add ``options`` / ``correctAnswer`` to each answer detail whose snapshot is known."""
    for record in records:
        questions = questions_by_record.get(str(record.get("id") or ""))
        details = record.get("answersDetail")
        if not questions or not isinstance(details, list):
            continue
        for index, detail in enumerate(details):
            if not isinstance(detail, dict) or index >= len(questions):
                continue
            question = questions[index]
            if not isinstance(question, Mapping) or not _same_stem(detail, question):
                continue  # never attach another question's key to this answer
            options = option_texts(question)
            if options:
                detail["options"] = options
            answer = correct_answer_text(question)
            if answer:
                detail["correctAnswer"] = answer
    return records


def attach_to_records(records: list[dict]) -> list[dict]:
    ids = [str(r.get("id") or "") for r in records if str(r.get("id") or "").startswith("attempt-")]
    if not ids:
        return records
    snapshots: dict[str, list[dict]] = {}
    with common_db.read_connection() as (conn, kind):
        ph = common_db.placeholder(kind)
        for start in range(0, len(ids), _CHUNK):
            chunk = ids[start:start + _CHUNK]
            rows = conn.execute(
                f"SELECT record_id, questions_json FROM exam_attempts "
                f"WHERE record_id IN ({','.join([ph] * len(chunk))})",
                tuple(chunk),
            ).fetchall()
            for row in rows:
                mapped = dict(row)
                try:
                    data = json.loads(mapped.get("questions_json") or "[]")
                except (TypeError, ValueError):
                    continue
                if isinstance(data, list):
                    snapshots[str(mapped.get("record_id") or "")] = [q for q in data if isinstance(q, dict)]
    return attach_question_details(records, snapshots)
