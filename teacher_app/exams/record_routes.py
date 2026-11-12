"""Canonical legacy-compatible exam-record HTTP routes."""
from __future__ import annotations

from flask import g, jsonify, request

from teacher_app.common.auth import has_permission
from teacher_app.exams import record_snapshot, records


def _app(owner):
    return getattr(owner, "app", owner)


def _current_user(owner=None):
    if hasattr(g, "teacher_user"):
        return g.teacher_user
    resolver = getattr(owner, "_current_user", None)
    return resolver() if callable(resolver) else None


def _require_admin(owner=None):
    user = _current_user(owner)
    if not user:
        return jsonify({
            "error": "請先以管理者帳號登入。",
            "loginRequired": True,
        }), 401
    if not has_permission(user, "system.manage"):
        return jsonify({"error": "權限不足：此功能限教學管理者使用。"}), 403
    return None


def _require_reviewer(owner=None):
    user = _current_user(owner)
    if not user:
        return None, (jsonify({
            "error": "請先登入後再進行考核批改。",
            "loginRequired": True,
        }), 401)
    if not has_permission(user, "evaluation.review"):
        return None, (jsonify({"error": "權限不足：此帳號不可進行考核批改。"}), 403)
    return user, None


def _require_record_reader(owner=None):
    """Allow system-wide readers or clinical reviewers with resource scope."""
    user = _current_user(owner)
    if not user:
        return None, (jsonify({
            "error": "請先登入後再查看考核紀錄。",
            "loginRequired": True,
        }), 401)
    if has_permission(user, "system.manage") or has_permission(user, "evaluation.review"):
        return user, None
    return None, (jsonify({"error": "權限不足：此帳號不可查看考核批改紀錄。"}), 403)


def register_record_routes(owner):
    app = _app(owner)
    if app.extensions.get("teacher_record_routes_registered"):
        return app

    def api_review_record(record_id):
        reviewer, denied = _require_reviewer(owner)
        if denied:
            return denied
        try:
            return jsonify(records.review_record(
                record_id,
                request.get_json(silent=True) or {},
                reviewer_user=reviewer,
            ))
        except records.RecordError as exc:
            return jsonify({"error": str(exc)}), exc.status

    def api_create_record():
        user = _current_user(owner)
        if not user:
            return jsonify({"error": "請先登入後再使用教材。", "loginRequired": True}), 401
        try:
            record_id = records.create_record(user, request.get_json(silent=True) or {})
        except records.RecordError as exc:
            return jsonify({"error": str(exc)}), exc.status
        return jsonify({"ok": True, "id": record_id})

    def api_list_records():
        user, denied = _require_record_reader(owner)
        if denied:
            return denied
        rows = records.list_records()
        # Staff-only: options and answer key for the Word export, read from each attempt's frozen snapshot.
        try:
            rows = record_snapshot.attach_to_records(rows)
        except Exception:
            pass  # the results list itself must never fail because of export extras
        # System administration retains the existing full read-only overview.
        # Clinical reviewers receive only records that the same canonical
        # resource-scope guard would allow them to review. This keeps the
        # teacher action queue -> scoring workspace handoff from leaking other
        # learners or failing after the teacher clicks an authorized task.
        if has_permission(user, "system.manage"):
            return jsonify(rows)
        return jsonify([row for row in rows if records.can_review_record(user, row)])

    def api_clear_records():
        denied = _require_admin(owner)
        if denied:
            return denied
        records.clear_records()
        return jsonify({"ok": True})

    app.add_url_rule("/api/records/<record_id>/review", endpoint="api_review_record", view_func=api_review_record, methods=["PATCH"])
    app.add_url_rule("/api/records", endpoint="api_create_record", view_func=api_create_record, methods=["POST"])
    app.add_url_rule("/api/records", endpoint="api_list_records", view_func=api_list_records, methods=["GET"])
    app.add_url_rule("/api/records", endpoint="api_clear_records", view_func=api_clear_records, methods=["DELETE"])
    app.extensions["teacher_record_routes_registered"] = True
    return app


__all__ = ["register_record_routes"]