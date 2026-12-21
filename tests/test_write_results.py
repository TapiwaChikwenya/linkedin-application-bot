import utils


def test_write_results_keeps_prior_lines(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    utils.writeResults("first apply")
    utils.writeResults("second apply")
    files = list((tmp_path / "data").glob("Applied Jobs DATA - *.txt"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    assert "first apply" in text
    assert "second apply" in text


def test_write_results_appends_when_existing_file_cannot_be_read(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    path = data / f"Applied Jobs DATA - {utils.time.strftime('%Y%m%d')}.txt"
    path.write_bytes(b"prior line\n\xff\xfe not utf-8\n")

    utils.writeResults("new apply")

    raw = path.read_bytes()
    assert b"prior line" in raw
    assert b"new apply" in raw
