"""The README feature index has to name the operator surfaces that ship."""

from pathlib import Path

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")


def test_readme_lists_caps_and_operator_surfaces():
    for needle in (
        "12 submitted applications",
        "25 in a local calendar day",
        "Start-Dashboard.cmd",
        "quota.py",
        "scheduler.py",
        "job_fit.py",
        "question_classifier.py",
        "GET /api/metrics",
        "docs/llm.md",
        "docs/metrics.md",
        "docs/dashboard.md",
        "docs/running.md",
        "docs/architecture.md",
        "a8068422",
        "CAPTCHA",
    ):
        assert needle in README, needle
