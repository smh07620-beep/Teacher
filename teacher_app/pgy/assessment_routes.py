"""HTTP routes for the PGY evaluation Word templates."""
from __future__ import annotations

import uuid
from pathlib import Path

from flask import g, jsonify, request

from teacher_app.common.auth import has_permission
from teacher_app.pgy import assessments
from teacher_app.pgy.template_runtime import PgyTemplateRuntime


def _current_user():
    return getattr(g, "teacher_user", None)


def _require_admin():
    user = _current_user()
    if not user:
        return jsonify({
            "error": "請先以管理者帳號登入。",
            "loginRequired": True,
        }), 401
    if not has_permission(user, "template.manage"):
        return jsonify({"error": "權限不足：此功能限教學管理者使用。"}), 403
    return None


def register_pgy_assessment_routes(owner, *, paths, template_runtime=None):
    app = getattr(owner, "app", owner)
    if app.extensions.get("teacher_pgy_assessment_routes_registered"):
        return app
    runtime = template_runtime or PgyTemplateRuntime(paths)

    def material_login_user():
        user = _current_user()
        if not user:
            return None, (jsonify({"error": "請先登入後再使用教材。", "loginRequired": True}), 401)
        return user, None

    def api_pgy_assessment_templates():
        _user, denied = material_login_user()
        if denied:
            return denied
        return jsonify(assessments.list_templates())

    def api_upload_pgy_assessment_template(template_type):
        denied = _require_admin()
        if denied:
            return denied
        if template_type not in assessments.PGY_ASSESSMENT_TYPES:
            return jsonify({"error": "不支援的評量範本類型"}), 400
        upload = request.files.get("file")
        if not upload or not upload.filename:
            return jsonify({"error": "請選擇檔案"}), 400
        ext = Path(upload.filename).suffix.lower()
        if ext not in {".docx", ".pdf"}:
            return jsonify({"error": "評量範本僅接受 .docx 或 .pdf"}), 400
        tmp = paths.tmp_dir / f"pgy-template-{template_type}-{uuid.uuid4().hex}{ext}"
        upload.save(tmp)
        try:
            validation = runtime.validate(tmp, ext)
            old = assessments.get_template(template_type)
            backend, key = runtime.store(tmp, template_type, upload.filename)
            assessments.save_template(template_type, upload.filename, backend, key)
            if old and (old.get("storage_key") or "") != key:
                runtime.delete(old)
            return jsonify({"ok": True, "templateType": template_type, "storageBackend": backend, "validation": validation})
        except ValueError as exc:
            return jsonify({"error": f"範本檢查失敗：{exc}"}), 400
        except Exception as exc:
            app.logger.exception("PGY template upload failed")
            return jsonify({"error": f"評量範本上傳失敗：{exc}"}), 500
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except Exception as exc:
                app.logger.warning(
                    "PGY template temp cleanup failed template_type=%s error_type=%s",
                    str(template_type or "")[:40],
                    type(exc).__name__,
                )

    def api_download_pgy_assessment_template(template_type):
        _user, denied = material_login_user()
        if denied:
            return denied
        row = assessments.get_template(template_type)
        if not row:
            return jsonify({"error": "尚未設定此評量範本"}), 404
        return runtime.send(row, inline=True)

    def api_delete_pgy_assessment_template(template_type):
        denied = _require_admin()
        if denied:
            return denied
        row = assessments.get_template(template_type)
        if not row:
            return jsonify({"ok": True})
        try:
            runtime.delete(row, best_effort=False)
        except Exception as exc:
            cause = getattr(exc, "cause", exc)
            app.logger.warning(
                "PGY template delete failed template_type=%s error_type=%s",
                str(template_type or "")[:40],
                type(cause).__name__,
            )
            return jsonify({"error": f"評量範本刪除失敗：{cause}"}), 502
        assessments.delete_template(template_type)
        return jsonify({"ok": True})

    for rule, endpoint, view, methods in (
        ("/api/pgy-assessment-templates", "api_pgy_assessment_templates", api_pgy_assessment_templates, ["GET"]),
        ("/api/pgy-assessment-templates/<template_type>", "api_upload_pgy_assessment_template", api_upload_pgy_assessment_template, ["POST"]),
        ("/api/pgy-assessment-templates/<template_type>/download", "api_download_pgy_assessment_template", api_download_pgy_assessment_template, ["GET"]),
        ("/api/pgy-assessment-templates/<template_type>", "api_delete_pgy_assessment_template", api_delete_pgy_assessment_template, ["DELETE"]),
    ):
        app.add_url_rule(rule, endpoint=endpoint, view_func=view, methods=methods)

    app.extensions["teacher_pgy_assessment_routes_registered"] = True
    return app


__all__ = ["register_pgy_assessment_routes"]
