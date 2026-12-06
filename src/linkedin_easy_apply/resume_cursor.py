"""Crash-resume cursor for a search that no longer contains the saved job."""


def should_rescan_without_cursor(*, cursor: str, reached: bool, rescanned: bool) -> bool:
    """True when every card was skipped because the saved job id never appeared.

    A second pass still obeys the run and day caps. It only happens once.
    """
    return bool(str(cursor or "").strip()) and not reached and not rescanned
