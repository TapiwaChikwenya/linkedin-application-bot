"""The daily Easy Apply audit log must not lose earlier lines."""

import os
import time

import pytest

from utils import writeResults


def test_write_results_keeps_earlier_lines(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    writeResults("job one")
    writeResults("job two")
    name = "Applied Jobs DATA - " + time.strftime("%Y%m%d") + ".txt"
    text = (tmp_path / "data" / name).read_text(encoding="utf-8")
    assert "job one" in text
    assert "job two" in text
    assert text.count("---- Applied Jobs Data ----") == 1


def test_write_results_leaves_the_log_intact_when_replace_fails(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    writeResults("job one")
    name = "Applied Jobs DATA - " + time.strftime("%Y%m%d") + ".txt"
    path = tmp_path / "data" / name
    before = path.read_text(encoding="utf-8")

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        writeResults("job two")
    assert path.read_text(encoding="utf-8") == before
    assert "job two" not in before
