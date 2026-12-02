"""Daily and per-run application caps to reduce account-restriction risk."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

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


def _trusted_count(raw_count: Any) -> int:
    """Return a non-negative integer count, or the daily cap when it is not one.

    ``bool`` is an ``int`` subclass, so ``int(False)`` is 0 and a file with
    ``"count": false`` or ``"count": -1`` used to look like a fresh day.
    """
    if isinstance(raw_count, (bool, float)):
        return unreadable_quota_count()
    try:
        count = int(raw_count)
    except (TypeError, ValueError):
        return unreadable_quota_count()
    if count < 0:
        return unreadable_quota_count()
    return count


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
    return {"date": _today(), "count": _trusted_count(payload.get("count", 0))}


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


def record_application(path: str = DEFAULT_QUOTA_PATH) -> int:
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
