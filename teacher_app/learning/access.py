"""Canonical learner-facing content visibility helpers.

A learner's persisted preferred training area/group remains the authoritative
personal learning scope. Content ownership and learner visibility are separate:
all materials/questions keep an owning group, while audience metadata may make
an item available to all staff or selected additional groups.

Production session users always carry preferred area/group. Isolated legacy
compatibility fixtures may omit both fields; those fixtures retain their prior
behavior so tests/adapters do not invent a false scope that production never
uses.
"""
from __future__ import annotations

import json
from typing import Any, Mapping

from teacher_app.common import scope
from teacher_app.common.auth import has_permission, has_role, user_roles


GLOBAL_LEARNING_ROLES = ("education_admin", "system_admin")
_SCOPE_KEYS = (
    "preferredArea",
    "preferred_area",
    "preferredGroup",
    "preferred_group",
)
_AUDIENCE_SCOPES = {"group_only", "all_staff", "multi_group", "source_only"}


def has_global_learning_access(user: Mapping[str, Any] | None) -> bool:
    return bool(user) and any(has_role(user, role) for role in GLOBAL_LEARNING_ROLES)


def has_explicit_learning_scope(user: Mapping[str, Any] | None) -> bool:
    if not user:
        return False
    return any(key in user for key in _SCOPE_KEYS)


def preferred_learning_scope(user: Mapping[str, Any] | None) -> tuple[str, str]:
    user = user or {}
    area = scope.normalize_area(
        user.get("preferredArea")
        or user.get("preferred_area")
        or scope.DEFAULT_TRAINING_AREA
    )
    group = scope.normalize_group(
        user.get("preferredGroup")
        or user.get("preferred_group")
        or scope.DEFAULT_GROUP
    )
    return area, group


def item_learning_scope(item: Mapping[str, Any] | None) -> tuple[str, str]:
    item = item or {}
    area = scope.normalize_area(
        item.get("area")
        or item.get("trainingArea")
        or item.get("training_area")
        or scope.DEFAULT_TRAINING_AREA
    )
    group = scope.normalize_group(
        item.get("ownerGroup")
        or item.get("owner_group")
        or item.get("group")
        or item.get("groupKey")
        or item.get("group_key")
        or scope.DEFAULT_GROUP
    )
    return area, group


def _audience_scope(item: Mapping[str, Any] | None) -> str:
    item = item or {}
    candidate = str(
        item.get("audienceScope")
        or item.get("audience_scope")
        or "group_only"
    ).strip().lower()
    return candidate if candidate in _AUDIENCE_SCOPES else "group_only"


def _audience_groups(item: Mapping[str, Any] | None) -> set[str]:
    item = item or {}
    raw = item.get("audienceGroups")
    if raw is None:
        raw = item.get("audience_groups")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "[]")
        except (TypeError, ValueError):
            raw = [part.strip() for part in raw.split(",") if part.strip()]
    if not isinstance(raw, (list, tuple, set)):
        return set()
    return {str(value).strip() for value in raw if str(value).strip() in scope.GROUPS}


def _username(user: Mapping[str, Any] | None) -> str:
    return str((user or {}).get("username") or "").strip().lower()


def assigned_course_grants(user: Mapping[str, Any] | None) -> frozenset[str]:
    """Course ids whose content this person may see because the COURSE is assigned.

    One rule for every kind of assignment (individual, group, all-staff): a person
    who is actively assigned a published, active course in their own training area
    may see that course, its materials and its exams, whichever group owns them.
    Owner group and the material "audience" setting only matter for content that is
    not part of an assigned course.  Cached per request.
    """
    username = _username(user)
    if not username:
        return frozenset()
    cache = None
    try:
        from flask import g, has_request_context

        if has_request_context():
            cache = g.__dict__.setdefault("_assigned_course_grants", {})
            if username in cache:
                return cache[username]
    except Exception:
        cache = None
    area, _group = preferred_learning_scope(user)
    try:
        from teacher_app.command_center import audience

        pgy_learner = audience.is_pgy_learner(user)
    except Exception:
        pgy_learner = False
    granted: set[str] = set()
    try:
        from teacher_app.courses import repository as course_repository

        for course_id in assigned_course_ids(user):
            course = course_repository.get_course(course_id)
            if not course or not course.get("active", True):
                continue
            if str(course.get("lifecycleStatus") or "published") != "published":
                continue
            course_area = scope.normalize_area(course.get("area"))
            if course_area != area and not (pgy_learner and course_area == "pgy"):
                continue
            granted.add(course_id)
    except Exception:
        return frozenset()
    result = frozenset(granted)
    if cache is not None:
        cache[username] = result
    return result


# Historical name, kept so older imports keep working; the rule is now course-wide.
personal_course_grants = assigned_course_grants


LEARNER_VIEW_PARAM = "view"
LEARNER_VIEW_VALUE = "learner"


def learner_view_requested() -> bool:
    """True when the current request comes from the learner reading area.

    The reading-area page sends ``?view=learner``.  The flag can only *narrow*
    what a person sees (assigned courses only), never widen it, so trusting it
    from the browser is safe; management pages simply do not send it.
    """
    try:
        from flask import has_request_context, request

        return has_request_context() and request.args.get(LEARNER_VIEW_PARAM) == LEARNER_VIEW_VALUE
    except Exception:
        return False


def is_assignment_gated(user: Mapping[str, Any] | None, learner_view: bool | None = None) -> bool:
    """Whether course-owned content is limited to the courses assigned to this person.

    Accounts whose only role is student are always limited.  Teachers, group
    leaders, administrators and auditors are limited only in the learner reading
    area (``learner_view``): management pages keep showing everything they may
    manage, but the reading area treats them like any other learner.
    """
    if learner_view is None:
        learner_view = learner_view_requested()
    if learner_view and user:
        return True
    roles = user_roles(user)
    return bool(roles) and all(role == "student" for role in roles)


def assigned_course_ids(user: Mapping[str, Any] | None) -> frozenset[str]:
    """Course ids actively assigned to this account (user, group or all targets)."""
    username = _username(user)
    if not username:
        return frozenset()
    cache = None
    try:
        from flask import g, has_request_context

        if has_request_context():
            cache = g.__dict__.setdefault("_assigned_course_ids", {})
            if username in cache:
                return cache[username]
    except Exception:
        cache = None
    area, group = preferred_learning_scope(user)
    try:
        from teacher_app.learning import assignment_repository

        from teacher_app.command_center import audience

        extra = {"pgy_learner": True} if audience.is_pgy_learner(user) else {}
        rows = assignment_repository.list_for_user(
            username=username, area=area, group=group, **extra
        )
        result = frozenset(assignment_repository.course_ids(rows))
    except Exception:
        # Fail closed: an unreadable assignment table must not widen student access.
        return frozenset()
    if cache is not None:
        cache[username] = result
    return result


def student_may_see_course(
    user: Mapping[str, Any] | None,
    course_id: str,
    learner_view: bool | None = None,
) -> bool:
    """Assignment gate for course-owned content; items without a course pass."""
    if not course_id or not is_assignment_gated(user, learner_view):
        return True
    return course_id in assigned_course_ids(user)


def _item_course_id(item: Mapping[str, Any]) -> str:
    for key in ("courseId", "course_id"):
        value = str(item.get(key) or "").strip()
        if value:
            return value
    # A course record itself (no courseId key, carries a lifecycle status).
    if "lifecycleStatus" in item or "lifecycle_status" in item:
        return str(item.get("id") or "").strip()
    return ""


def can_access_learning_item(
    user: Mapping[str, Any] | None,
    item: Mapping[str, Any] | None,
    learner_view: bool | None = None,
) -> bool:
    if not user or not item:
        return False
    if _audience_scope(item) == "source_only":
        # 僅供老師製作使用：學員一律不可見（先於其他放行規則）。
        if has_global_learning_access(user):
            return True
        _area, owner = item_learning_scope(item)
        _user_area, user_group = preferred_learning_scope(user)
        authoring = any(has_permission(user, name) for name in ("material.manage", "question.manage", "course.manage"))
        return authoring and owner == user_group
    if has_explicit_learning_scope(user) and not student_may_see_course(
        user, _item_course_id(item), learner_view
    ):
        return False
    if has_global_learning_access(user):
        return True
    if not has_explicit_learning_scope(user):
        return True

    item_area, owner_group = item_learning_scope(item)
    user_area, user_group = preferred_learning_scope(user)
    if item_area != user_area:
        return False
    if owner_group == user_group:
        return True

    audience = _audience_scope(item)
    if audience == "all_staff":
        return True
    if audience == "multi_group" and user_group in _audience_groups(item):
        return True
    course_id = _item_course_id(item)
    return bool(course_id) and course_id in assigned_course_grants(user)


def can_access_requested_scope(
    user: Mapping[str, Any] | None,
    area: object,
    group: object,
) -> bool:
    if not user:
        return False
    if has_global_learning_access(user):
        return True
    if not has_explicit_learning_scope(user):
        return True
    requested = (scope.normalize_area(area), scope.normalize_group(group))
    return requested == preferred_learning_scope(user)


__all__ = [
    "GLOBAL_LEARNING_ROLES",
    "assigned_course_grants",
    "can_access_learning_item",
    "can_access_requested_scope",
    "assigned_course_ids",
    "has_explicit_learning_scope",
    "has_global_learning_access",
    "is_assignment_gated",
    "learner_view_requested",
    "item_learning_scope",
    "personal_course_grants",
    "preferred_learning_scope",
    "student_may_see_course",
]
