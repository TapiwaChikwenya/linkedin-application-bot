from linkedin_easy_apply.resume_cursor import should_rescan_without_cursor


def test_missing_cursor_job_rescans_once():
    assert should_rescan_without_cursor(cursor="123", reached=False, rescanned=False) is True
    assert should_rescan_without_cursor(cursor="123", reached=False, rescanned=True) is False


def test_found_cursor_does_not_rescan():
    assert should_rescan_without_cursor(cursor="123", reached=True, rescanned=False) is False
    assert should_rescan_without_cursor(cursor="", reached=False, rescanned=False) is False
    assert should_rescan_without_cursor(cursor="  ", reached=False, rescanned=False) is False
