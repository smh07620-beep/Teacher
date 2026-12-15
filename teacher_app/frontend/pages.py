"""Canonical static page-shell routes."""
from __future__ import annotations

from flask import redirect, request, send_from_directory


def register_page_routes(app, *, static_dir, current_user):
    if app.extensions.get("teacher_page_routes_registered"):
        return app

    def index():
        return send_from_directory(static_dir, "index.html")

    def internal_area():
        return redirect("/?area=internal#home-groups")

    def pgy_area():
        return redirect("/?area=pgy#home-groups")

    def login_page():
        if current_user():
            target = str(request.args.get("next", "/") or "/")
            if not target.startswith("/") or target.startswith("//"):
                target = "/"
            return redirect(target)
        return send_from_directory(static_dir, "login.html")

    def account_page():
        if not current_user():
            return redirect("/login?next=%2Faccount")
        return send_from_directory(static_dir, "account.html")

    def reset_password_page():
        return send_from_directory(static_dir, "reset-password.html")

    def training_system():
        # RBAC registration replaces this endpoint with the canonical protected
        # workspace guard later in composition.  Keeping the route here gives
        # that guard a base-free page-shell owner.
        return send_from_directory(static_dir, "system.html")

    def group_page(group_key):
        # 2026-12 redesign: the learner group page.  Login is required; the API
        # decides what this person may see.
        if not current_user():
            return redirect(f"/login?next=%2Fg%2F{group_key}")
        return send_from_directory(static_dir, "group.html")

    def course_page(course_id):
        if not current_user():
            return redirect(f"/login?next=%2Fc%2F{course_id}")
        return send_from_directory(static_dir, "course.html")

    def evaluate_page():
        # 2026-12 redesign: 臨床教師「評核簽章」（討論紀錄、DOPS、mini-CEX）。
        if not current_user():
            return redirect("/login?next=%2Fevaluate")
        return send_from_directory(static_dir, "evaluate.html")

    def passport_page():
        # 2026-12 redesign: PGY 訓練護照（只用來看）。
        if not current_user():
            return redirect("/login?next=%2Fpassport")
        return send_from_directory(static_dir, "passport.html")

    def progress_page():
        # 2026-12 redesign: 學員進度大表（含輸出）。
        if not current_user():
            return redirect("/login?next=%2Fprogress")
        return send_from_directory(static_dir, "progress.html")

    def plans_page():
        # 2026-12 redesign: 系統管理 → 訓練計畫（年度版本）。
        if not current_user():
            return redirect("/login?next=%2Fplans")
        return send_from_directory(static_dir, "plans.html")

    def admin_console_page():
        # 2026-12 redesign: 系統管理（人員｜訓練計畫｜系統狀態）。
        if not current_user():
            return redirect("/login?next=%2Fmanage")
        return send_from_directory(static_dir, "manage.html")

    def announcements_page():
        # 2026-12 redesign: 教師工具 → 公告。
        if not current_user():
            return redirect("/login?next=%2Fannouncements")
        return send_from_directory(static_dir, "announcements.html")

    def _workspace_entry(next_path, workspace, persona, extra=None):
        from teacher_app.common.workspace_routes import workspace_url

        if not current_user():
            return redirect(f"/login?next={next_path.replace('/', '%2F')}")
        return redirect(workspace_url(workspace, persona=persona, params=extra or {}))

    def teach_entry():
        """Short, bookmarkable address for the teacher workspace (RBAC still decides what loads)."""
        return _workspace_entry("/teach", "course-materials", "teacher")

    def admin_entry():
        """Short, bookmarkable address for the system area, opening on the health overview."""
        return _workspace_entry("/admin", "system", "system")

    for rule, endpoint, view in (
        ("/", "index", index),
        ("/internal", "internal_area", internal_area),
        ("/pgy", "pgy_area", pgy_area),
        ("/login", "login_page", login_page),
        ("/account", "account_page", account_page),
        ("/reset-password", "reset_password_page", reset_password_page),
        ("/system", "training_system", training_system),
        ("/teach", "teach_entry", teach_entry),
        ("/admin", "admin_entry", admin_entry),
        ("/g/<group_key>", "learner_group_page", group_page),
        ("/c/<course_id>", "learner_course_page", course_page),
        ("/evaluate", "teacher_evaluate_page", evaluate_page),
        ("/passport", "learner_passport_page", passport_page),
        ("/progress", "teacher_progress_page", progress_page),
        ("/plans", "training_plans_page", plans_page),
        ("/manage", "admin_console_page", admin_console_page),
        ("/announcements", "announcements_page", announcements_page),
    ):
        app.add_url_rule(rule, endpoint=endpoint, view_func=view, methods=["GET"])

    app.extensions["teacher_page_routes_registered"] = True
    return app


__all__ = ["register_page_routes"]
