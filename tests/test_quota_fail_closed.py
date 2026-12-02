"""A damaged daily-cap file must not look like a fresh day."""
from linkedin_easy_apply.operator_settings import resolve_application_caps
from linkedin_easy_apply.quota import (
    applications_today,
    load_quota,
    record_application,
    remaining_applications,
)


def test_missing_quota_file_starts_at_zero(tmp_path):
    path = tmp_path / "quota.json"
    assert load_quota(str(path))["count"] == 0
    assert applications_today(str(path)) == 0


def test_corrupt_quota_file_exhausts_the_daily_cap(tmp_path):
    path = tmp_path / "quota.json"
    path.write_text("{not json", encoding="utf-8")
    day_cap = int(resolve_application_caps()["max_per_day"])
    assert applications_today(str(path)) == day_cap
    assert remaining_applications(0, max_per_run=12, max_per_day=day_cap, path=str(path)) == 0


def test_non_numeric_count_exhausts_the_daily_cap(tmp_path):
    path = tmp_path / "quota.json"
    today = load_quota(str(tmp_path / "missing.json"))["date"]
    path.write_text(f'{{"date": "{today}", "count": "lots"}}', encoding="utf-8")
    assert applications_today(str(path)) == int(resolve_application_caps()["max_per_day"])


def test_negative_or_boolean_count_exhausts_the_daily_cap(tmp_path):
    today = load_quota(str(tmp_path / "missing.json"))["date"]
    day_cap = int(resolve_application_caps()["max_per_day"])
    for raw in ('-5', 'false', 'true', '1.5'):
        path = tmp_path / f"quota-{raw}.json"
        path.write_text(f'{{"date": "{today}", "count": {raw}}}', encoding="utf-8")
        assert applications_today(str(path)) == day_cap
        assert remaining_applications(0, path=str(path)) == 0


def test_record_application_replaces_the_file_in_one_write(tmp_path):
    path = tmp_path / "quota.json"
    record_application(str(path))
    assert not (tmp_path / "quota.json.tmp").exists()
    assert applications_today(str(path)) == 1
    text = path.read_text(encoding="utf-8")
    assert text.startswith("{")
    assert "count" in text
