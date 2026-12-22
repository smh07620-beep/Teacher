"""Per-call memory for screens that look at many learners at once.

The progress table and the evaluation list ask the same questions for every
learner × course (all courses, all materials, all exams ...).  Inside
``bulk_reads()`` each identical read hits the database once.  It is held in a
ContextVar, so it never leaks into another request or outlives the block, and
outside the block every function behaves exactly as before.

Only wrap read-only work: a value written inside the block is not re-read.
"""
from __future__ import annotations

import functools
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Hashable

_store: ContextVar[dict | None] = ContextVar("teacher_bulk_reads", default=None)


@contextmanager
def bulk_reads():
    if _store.get() is not None:
        yield
        return
    token = _store.set({})
    try:
        yield
    finally:
        _store.reset(token)


def active() -> bool:
    return _store.get() is not None


def _copy(value: Any) -> Any:
    # Callers often adjust the rows they receive; hand out separate top-level rows.
    if isinstance(value, list):
        return [dict(item) if isinstance(item, dict) else item for item in value]
    return dict(value) if isinstance(value, dict) else value


def remember(key: Hashable, read: Callable[[], Any]) -> Any:
    store = _store.get()
    if store is None:
        return read()
    if key not in store:
        store[key] = read()
    return _copy(store[key])


def memo(fn: Callable) -> Callable:
    """Decorator for repository reads with plain (hashable) arguments."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if _store.get() is None:
            return fn(*args, **kwargs)
        key = (fn.__module__, fn.__qualname__, args, tuple(sorted(kwargs.items())))
        try:
            hash(key)
        except TypeError:
            return fn(*args, **kwargs)
        return remember(key, lambda: fn(*args, **kwargs))

    return wrapper


__all__ = ["active", "bulk_reads", "memo", "remember"]
