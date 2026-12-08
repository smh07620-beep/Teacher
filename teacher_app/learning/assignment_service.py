"""Canonical rules for general course learning assignments."""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Mapping, Sequence

from teacher_app.auth import accounts as auth_accounts
from teacher_app.common import scope
from teacher_app.common.auth import has_permission, has_role
from teacher_app.common.errors import ApiError
from teacher_app.courses import repository as course_repository
from teacher_app.learning import access as learning_access
from teacher_app.learning import assignment_repository


ASSIGNEE_TYPES = {"user", "group", "all", "pgy"}
TYPE_PRIORITY = {"all": 0, "pgy": 1, "group": 1, "user": 2}


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _username(user: Mapping[str, Any] | None) -> str:
    return str((user or {}).get("username") or "").strip().lower()


def _require_actor(user: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if not user:
        raise ApiError(
            "LOGIN_REQUIRED",
            "請先登入。",
            status=401,
            extra={"loginRequired": True},
        )
    return user


def _require_manager(user: Mapping[str, Any] | None) -> Mapping[str, Any]:
    actor = _require_actor(user)
    if not has_permission(actor, "learning.assign"):
        raise ApiError("FORBIDDEN", "權限不足。", status=403)
    return actor


def _global_manager(user: Mapping[str, Any]) -> bool:
    return has_role(user, "education_admin") or has_role(user, "system_admin")


def _active_account(username: str) -> dict[str, Any] | None:
    wanted = str(username or "").strip().lower()
    if not wanted:
        return None
    for account in auth_accounts.list_accounts():
        if str(account.get("username") or "").strip().lower() != wanted:
            continue
        return account if account.get("active", True) else None
    return None


def _assert_individual_recipient_scope(
    assignment: Mapping[str, Any],
    actor: Mapping[str, Any] | None = None,
) -> None:
    assignee_type = str(
        assignment.get("assigneeType") or assignment.get("assignee_type") or ""
    )
    if assignee_type != "user":
        return
    username = str(
        assignment.get("assigneeKey") or assignment.get("assignee_key") or ""
    ).strip().lower()
    account = _active_account(username)
    if not account:
        raise ApiError("ASSIGNEE_NOT_FOUND", "找不到可指派的使用者帳號。", status=400)
    target_area = scope.normalize_area(account.get("preferredArea"))
    target_group = scope.normalize_group(account.get("preferredGroup"))
    course_area = scope.normalize_area(
        assignment.get("area") or assignment.get("training_area")
    )
    course_group = scope.normalize_group(
        assignment.get("group") or assignment.get("group_key")
    )
    # Education/system administrators may individually assign a person from another
    # group; that assignment is the explicit grant that opens this one course to them.
    cross_group_ok = bool(actor) and _global_manager(actor)
    if target_area != course_area or (target_group != course_group and not cross_group_ok):
        raise ApiError(
            "ASSIGNEE_SCOPE_MISMATCH",
            "指定人員目前不屬於此課程的訓練區／組別，請改選同組人員。",
            status=400,
        )


def _assert_manager_scope(user: Mapping[str, Any], assignment: Mapping[str, Any]) -> None:
    _assert_individual_recipient_scope(assignment, user)
    if _global_manager(user):
        return
    if not has_role(user, "group_leader"):
        raise ApiError("FORBIDDEN", "權限不足。", status=403)
    own_area, own_group = learning_access.preferred_learning_scope(user)
    assignment_area = scope.normalize_area(
        assignment.get("area") or assignment.get("training_area")
    )
    assignment_group = scope.normalize_group(
        assignment.get("group") or assignment.get("group_key")
    )
    if assignment_area != own_area or assignment_group != own_group:
        raise ApiError("ASSIGNMENT_SCOPE_DENIED", "此課程不在你的組別範圍。", status=403)
    assignee_type = str(
        assignment.get("assigneeType") or assignment.get("assignee_type") or ""
    )
    if assignee_type and assignee_type not in {"group", "user", "pgy"}:
        raise ApiError(
            "ASSIGNMENT_SCOPE_DENIED",
            "組長只能指派自己組別的整組課程、PGY 學員或指定同組人員。",
            status=403,
        )


def _parse_due(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = dt.datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise ApiError("INVALID_ASSIGNMENT_DUE_AT", "截止時間格式不正確。", status=400) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc).isoformat()


def _assignee_key(assignee_type: str, value: Any, *, course_group: str) -> str:
    raw = str(value or "").strip()
    if assignee_type == "user":
        if not raw:
            raise ApiError("ASSIGNEE_REQUIRED", "個人指派必須指定使用者。", status=400)
        return raw.lower()[:120]
    if assignee_type == "group":
        requested = scope.normalize_group(raw or course_group)
        if requested != course_group:
            raise ApiError(
                "ASSIGNMENT_SCOPE_MISMATCH",
                "組別指派必須與課程所屬組別一致。",
                status=400,
            )
        return requested
    return "*"


def build_assignment(
    actor: Mapping[str, Any],
    data: Mapping[str, Any],
) -> dict[str, Any]:
    if not isinstance(data, Mapping):
        raise ApiError("INVALID_ASSIGNMENT", "指派資料格式不正確。", status=400)
    course_id = str(data.get("courseId") or "").strip()
    course = course_repository.get_course(course_id)
    if not course:
        raise ApiError("COURSE_NOT_FOUND", "找不到課程。", status=404)
    course_active = bool(course.get("active", True))
    lifecycle = str(
        course.get("lifecycleStatus")
        or ("published" if course_active else "draft")
    )
    if lifecycle != "published" or not course_active:
        raise ApiError(
            "COURSE_NOT_PUBLISHED",
            "課程尚未正式發布，請先完成發布檢查再指派學員。",
            status=409,
        )

    assignee_type = str(data.get("assigneeType") or "").strip().lower()
    if assignee_type not in ASSIGNEE_TYPES:
        raise ApiError(
            "INVALID_ASSIGNEE_TYPE",
            "指派對象必須是個人、組別、PGY 學員或全體。",
            status=400,
        )

    course_area = scope.normalize_area(course.get("area"))
    course_group = scope.normalize_group(course.get("group"))
    key = _assignee_key(
        assignee_type,
        data.get("assigneeKey"),
        course_group=course_group,
    )
    now = _now()
    return {
        "id": f"la-{uuid.uuid4().hex[:16]}",
        "course_id": course_id,
        "training_area": course_area,
        "group_key": course_group,
        "assignee_type": assignee_type,
        "assignee_key": key,
        "required": bool(data.get("required", True)),
        "due_at": _parse_due(data.get("dueAt")),
        "assigned_at": now,
        "assigned_by": _username(actor),
        "active": True,
        "created_at": now,
        "updated_at": now,
    }


def resolve_assignments(
    assignments: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Collapse overlapping all/group/user rows into one course-level obligation."""
    merged: dict[str, dict[str, Any]] = {}
    for raw in assignments:
        item = dict(raw)
        course_id = str(item.get("courseId") or "").strip()
        if not course_id:
            continue
        current = merged.get(course_id)
        if current is None:
            current = dict(item)
            current["sourceAssignmentIds"] = [str(item.get("id") or "")]
            merged[course_id] = current
            continue

        current["sourceAssignmentIds"].append(str(item.get("id") or ""))
        current["required"] = bool(current.get("required")) or bool(item.get("required"))
        due_values = [
            str(value or "").strip()
            for value in (current.get("dueAt"), item.get("dueAt"))
            if str(value or "").strip()
        ]
        current["dueAt"] = min(due_values) if due_values else ""
        if TYPE_PRIORITY.get(str(item.get("assigneeType") or ""), -1) > TYPE_PRIORITY.get(
            str(current.get("assigneeType") or ""), -1
        ):
            for key in ("id", "assigneeType", "assigneeKey", "assignedAt", "assignedBy"):
                current[key] = item.get(key)

    values = list(merged.values())
    values.sort(
        key=lambda item: (
            0 if item.get("required") else 1,
            str(item.get("dueAt") or "9999"),
            str(item.get("courseId") or ""),
        )
    )
    return values


def list_for_user(user: Mapping[str, Any]) -> list[dict[str, Any]]:
    username = _username(user)
    if not username:
        return []
    area, group = learning_access.preferred_learning_scope(user)
    from teacher_app.command_center import audience

    rows = assignment_repository.list_for_user(
        username=username,
        area=area,
        group=group,
        **({"pgy_learner": True} if audience.is_pgy_learner(user) else {}),
    )
    return resolve_assignments(rows)


def mine(user: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    actor = _require_actor(user)
    return list_for_user(actor)


def admin_list(
    actor: Mapping[str, Any] | None,
    *,
    area: str = "",
    group: str = "",
    include_inactive: bool = False,
) -> list[dict[str, Any]]:
    user = _require_manager(actor)
    rows = assignment_repository.list_assignments(include_inactive=include_inactive)
    try:
        wanted_area = (
            scope.validate_area(area, default=None) if str(area or "").strip() else ""
        )
        wanted_group = (
            scope.validate_group(group, default=None) if str(group or "").strip() else ""
        )
    except ValueError as exc:
        raise ApiError("INVALID_SCOPE", str(exc), status=400) from exc
    global_manager = _global_manager(user)
    if not global_manager:
        own_area, own_group = learning_access.preferred_learning_scope(user)
        if wanted_group and wanted_group != own_group:
            raise ApiError("ASSIGNMENT_SCOPE_DENIED", "此組別不在你的授權範圍。", status=403)
        wanted_area = wanted_area or own_area
        wanted_group = own_group

    values = []
    for item in rows:
        if wanted_area and str(item.get("area") or "") != wanted_area:
            continue
        if wanted_group and str(item.get("group") or "") != wanted_group:
            continue
        if not global_manager and str(item.get("assigneeType") or "") not in {"group", "user", "pgy"}:
            continue
        values.append(item)
    return values


def audience_options(
    actor: Mapping[str, Any] | None,
    *,
    area: str = "",
    group: str = "",
) -> dict[str, Any]:
    """Return scoped group/person choices for assignment UIs without exposing admin APIs."""
    user = _require_manager(actor)
    try:
        wanted_area = (
            scope.validate_area(area, default=None) if str(area or "").strip() else ""
        )
        wanted_group = (
            scope.validate_group(group, default=None) if str(group or "").strip() else ""
        )
    except ValueError as exc:
        raise ApiError("INVALID_SCOPE", str(exc), status=400) from exc

    global_manager = _global_manager(user)
    if not global_manager:
        own_area, own_group = learning_access.preferred_learning_scope(user)
        if wanted_group and wanted_group != own_group:
            raise ApiError("ASSIGNMENT_SCOPE_DENIED", "此組別不在你的授權範圍。", status=403)
        wanted_area = wanted_area or own_area
        wanted_group = own_group

    group_keys = [
        key for key in scope.GROUPS
        if wanted_area != "internal" or key not in scope.PGY_ONLY_GROUPS
    ]
    if not global_manager:
        group_keys = [wanted_group]
    group_keys.sort(key=lambda key: (0 if key == wanted_group else 1, list(scope.GROUPS).index(key)))
    groups = [
        {"key": key, "label": scope.GROUPS.get(key, key), "preferred": key == wanted_group}
        for key in group_keys
    ]

    people: list[dict[str, Any]] = []
    for account in auth_accounts.list_accounts():
        if not account.get("active", True):
            continue
        account_area = scope.normalize_area(account.get("preferredArea"))
        account_group = scope.normalize_group(account.get("preferredGroup"))
        # Individual course assignments are resolved in the learner's own area/group.
        # Only show accounts that can actually receive the currently scoped course.
        if wanted_area and account_area != wanted_area:
            continue
        # Administrators may also pick people from other groups of the same area;
        # group leaders stay inside their own group.
        if wanted_group and account_group != wanted_group and not global_manager:
            continue
        username = str(account.get("username") or "").strip()
        if not username:
            continue
        people.append({
            "username": username,
            "name": str(account.get("name") or username),
            "empId": str(account.get("empId") or ""),
            "preferredArea": account_area,
            "preferredGroup": account_group,
            "groupLabel": scope.GROUPS.get(account_group, account_group),
            "crossGroup": bool(wanted_group) and account_group != wanted_group,
        })
    people.sort(key=lambda item: (
        0 if item.get("preferredGroup") == wanted_group else 1,
        str(item.get("name") or "").casefold(),
        str(item.get("empId") or "").casefold(),
        str(item.get("username") or "").casefold(),
    ))

    return {
        "area": wanted_area,
        "group": wanted_group,
        "groups": groups,
        "people": people,
        "allowedAssigneeTypes": ["group", "pgy", "user", "all"] if global_manager else ["group", "pgy", "user"],
    }


def assigned_course_ids(user: Mapping[str, Any]) -> set[str]:
    return assignment_repository.course_ids(list_for_user(user))


def create_assignment(actor: Mapping[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    user = _require_manager(actor)
    values = build_assignment(user, data)
    _assert_manager_scope(user, assignment_repository.assignment_to_dict(values))
    for existing in assignment_repository.list_assignments(include_inactive=True):
        if (
            str(existing.get("courseId") or "") == str(values.get("course_id") or "")
            and str(existing.get("assigneeType") or "") == str(values.get("assignee_type") or "")
            and str(existing.get("assigneeKey") or "") == str(values.get("assignee_key") or "")
        ):
            if existing.get("active", True):
                raise ApiError(
                    "ASSIGNMENT_EXISTS",
                    "此課程已經有相同對象的有效指派。",
                    status=409,
                )
            return assignment_repository.update_assignment(
                str(existing.get("id") or ""),
                required=bool(values.get("required", True)),
                due_at=str(values.get("due_at") or ""),
                active=True,
                updated_at=_now(),
            ) or existing
    return assignment_repository.insert_assignment(values)


def deactivate_assignment(assignment_id: str) -> dict[str, Any]:
    assignment = assignment_repository.get_assignment(assignment_id)
    if not assignment:
        raise ApiError("ASSIGNMENT_NOT_FOUND", "找不到學習指派。", status=404)
    return assignment_repository.set_active(
        assignment_id,
        False,
        updated_at=_now(),
    ) or assignment


def update_assignment(
    actor: Mapping[str, Any] | None,
    assignment_id: str,
    data: Mapping[str, Any],
) -> dict[str, Any]:
    user = _require_manager(actor)
    assignment = assignment_repository.get_assignment(assignment_id)
    if not assignment:
        raise ApiError("ASSIGNMENT_NOT_FOUND", "找不到學習指派。", status=404)
    _assert_manager_scope(user, assignment)
    if not isinstance(data, Mapping):
        raise ApiError("INVALID_ASSIGNMENT", "指派資料格式不正確。", status=400)
    allowed = {"required", "dueAt", "active"}
    if any(key not in allowed for key in data):
        raise ApiError(
            "ASSIGNMENT_UPDATE_INVALID",
            "只能調整必修狀態、截止時間或啟用狀態。",
            status=400,
        )
    required = bool(data.get("required", assignment.get("required", True)))
    due_at = (
        _parse_due(data.get("dueAt"))
        if "dueAt" in data
        else str(assignment.get("dueAt") or "")
    )
    active = bool(data.get("active", assignment.get("active", True)))
    return assignment_repository.update_assignment(
        assignment_id,
        required=required,
        due_at=due_at,
        active=active,
        updated_at=_now(),
    ) or assignment


__all__ = [
    "ASSIGNEE_TYPES",
    "TYPE_PRIORITY",
    "assigned_course_ids",
    "audience_options",
    "build_assignment",
    "create_assignment",
    "deactivate_assignment",
    "admin_list",
    "list_for_user",
    "mine",
    "resolve_assignments",
    "update_assignment",
]
