"""Daily and per-run application caps to reduce account-restriction risk."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

DEFAULT_QUOTA_PATH = os.path.join("data", "application_quota.json")


def _today() -> str:
    return datetime.now(timezone.utc).astimezone().date().isoformat()


def unreadable_quota_count() -> int:
    """Daily count used when the quota file exists but cannot be trusted.

    A torn write used to parse as "zero applies today", which reopened the
    cap. Returning the configured daily cap keeps the run stopped. It does
    not raise the cap.
    """
    try:
        from linkedin_easy_apply.operator_settings import resolve_application_caps

        return max(1, int(resolve_application_caps()["max_per_day"]))
    except (OSError, TypeError, ValueError, ImportError, AttributeError):
        return 25


def load_quota(path: str = DEFAULT_QUOTA_PATH) -> dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
    except FileNotFoundError:
        return {"date": _today(), "count": 0}
    except (json.JSONDecodeError, OSError, UnicodeError, ValueError):
        return {"date": _today(), "count": unreadable_quota_count()}
    if not isinstance(payload, dict):
        return {"date": _today(), "count": unreadable_quota_count()}
    if payload.get("date") != _today():
        return {"date": _today(), "count": 0}
    try:
        count = int(payload.get("count", 0))
    except (TypeError, ValueError):
        count = unreadable_quota_count()
    return {"date": _today(), "count": max(0, count)}


def save_quota(payload: dict[str, Any], path: str = DEFAULT_QUOTA_PATH) -> None:
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def applications_today(path: str = DEFAULT_QUOTA_PATH, store: Any | None = None) -> int:
    """Stricter of the quota file and SQLite applies for the local day.

    Imported text logs update jobs and leave application_quota.json alone.
    Counting only the file lets a day continue past the cap.
    """
    file_count = int(load_quota(path)["count"])
    if store is None:
        return file_count
    return max(file_count, int(store.count_applied_on_local_day()))


def _lock_quota_handle(handle) -> None:
    """Block until this process holds an exclusive lock on the quota lock file."""
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        if handle.read(1) == b"":
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        return
    import fcntl

    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)


def _unlock_quota_handle(handle) -> None:
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        return
    import fcntl

    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def _quota_lock(path: str) -> Iterator[None]:
    """Serialize read-modify-write of the daily quota file.

    Two local processes can both read count N and both write N+1. The file
    replace is atomic, so the second write wins and one application is not
    counted. The caps stay where they are; this only stops a lost increment.
    """
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    handle = open(path + ".lock", "a+b")
    locked = False
    try:
        _lock_quota_handle(handle)
        locked = True
        yield
    finally:
        if locked:
            _unlock_quota_handle(handle)
        handle.close()


def record_application(path: str = DEFAULT_QUOTA_PATH) -> int:
    with _quota_lock(path):
        payload = load_quota(path)
        payload["count"] = int(payload["count"]) + 1
        save_quota(payload, path)
        return int(payload["count"])


def remaining_applications(
    applied_this_run: int,
    max_per_run: int | None = None,
    max_per_day: int | None = None,
    path: str = DEFAULT_QUOTA_PATH,
    store: Any | None = None,
) -> int:
    from linkedin_easy_apply.operator_settings import resolve_application_caps

    caps = resolve_application_caps(
        store=store,
        fallback_run=max_per_run,
        fallback_day=max_per_day,
    )
    run_cap = int(caps["max_per_run"])
    day_cap = int(caps["max_per_day"])
    run_left = max(0, run_cap - applied_this_run)
    day_left = max(0, day_cap - applications_today(path, store=store))
    return min(run_left, day_left)
