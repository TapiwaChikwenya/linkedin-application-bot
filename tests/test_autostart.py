import subprocess
import xml.etree.ElementTree as ET

from linkedin_easy_apply.autostart import (
    TASK_NAME,
    build_task_xml,
    ensure_logon_task,
    install_logon_task,
    query_logon_task,
    remove_logon_task,
    set_logon_task,
)
from linkedin_easy_apply.store import Store


def _runner(calls, code=0, stdout="", stderr=""):
    def run(args, **_kwargs):
        calls.append(list(args))
        return subprocess.CompletedProcess(args, code, stdout=stdout, stderr=stderr)

    return run


_NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


def _xml_root(xml: str) -> ET.Element:
    body = xml.split("?>", 1)[1]
    return ET.fromstring(body)


def test_task_xml_is_a_logon_task_without_a_time_limit(tmp_path):
    pythonw = tmp_path / "pythonw.exe"
    xml = build_task_xml(str(tmp_path), str(pythonw), "MACHINE\\Operator")
    root = _xml_root(xml)
    assert root.find("t:Triggers/t:LogonTrigger/t:Delay", _NS).text == "PT30S"
    assert root.find("t:Settings/t:ExecutionTimeLimit", _NS).text == "PT0S"
    assert root.find("t:Settings/t:DisallowStartIfOnBatteries", _NS).text == "false"
    command = root.find("t:Actions/t:Exec/t:Command", _NS).text
    assert command.endswith("pythonw.exe")
    assert root.find("t:Actions/t:Exec/t:Arguments", _NS).text == "-m linkedin_easy_apply --service"
    assert root.find("t:Actions/t:Exec/t:WorkingDirectory", _NS).text == str(tmp_path)
    assert root.find("t:Triggers/t:LogonTrigger/t:UserId", _NS).text == "MACHINE\\Operator"
    assert "SYSTEM" not in xml


def test_task_xml_escapes_paths():
    xml = build_task_xml(r"C:\a&b", r"C:\py\pythonw.exe", "")
    root = _xml_root(xml)
    assert root.find("t:Actions/t:Exec/t:WorkingDirectory", _NS).text == r"C:\a&b"
    assert root.find("t:Triggers/t:LogonTrigger/t:UserId", _NS) is None


def test_install_and_query_use_schtasks_without_a_window(tmp_path, monkeypatch):
    calls = []
    pythonw = tmp_path / "pythonw.exe"
    pythonw.write_bytes(b"")
    monkeypatch.setattr(
        "linkedin_easy_apply.session.windowless_interpreter",
        lambda _root: str(pythonw),
    )
    installed = install_logon_task(str(tmp_path), runner=_runner(calls), user_id="MACHINE\\Operator")
    assert installed["ok"] is True
    assert installed["enabled"] is True
    assert calls[0][:4] == ["schtasks", "/Create", "/TN", TASK_NAME]
    assert (tmp_path / "data" / "autostart-task.xml").is_file()
    calls.clear()
    found = query_logon_task(runner=_runner(calls, stdout="Status: Ready"))
    assert found["enabled"] is True
    assert calls[0][:4] == ["schtasks", "/Query", "/TN", TASK_NAME]
    missing = query_logon_task(runner=_runner([], code=1, stderr="ERROR: The system cannot find the file specified."))
    assert missing["enabled"] is False
    assert missing["error"] == ""


def test_remove_treats_a_missing_task_as_off():
    removed = remove_logon_task(
        runner=_runner([], code=1, stderr="ERROR: The system cannot find the file specified.")
    )
    assert removed["ok"] is True
    assert removed["enabled"] is False


def test_ensure_skips_when_the_operator_turned_autostart_off(tmp_path):
    store = Store(str(tmp_path / "assistant.sqlite"))
    store.set_setting("autostart", "0")

    def boom(*_args, **_kwargs):
        raise AssertionError("schtasks should not run")

    result = ensure_logon_task(store, str(tmp_path), runner=boom)
    assert result["skipped"] is True
    assert result["enabled"] is False


def test_set_logon_task_persists_the_preference(tmp_path, monkeypatch):
    store = Store(str(tmp_path / "assistant.sqlite"))
    pythonw = tmp_path / "pythonw.exe"
    pythonw.write_bytes(b"")
    monkeypatch.setattr(
        "linkedin_easy_apply.session.windowless_interpreter",
        lambda _root: str(pythonw),
    )
    calls = []
    enabled = set_logon_task(store, str(tmp_path), True, runner=_runner(calls))
    assert enabled["ok"] is True
    assert store.get_setting("autostart") == "1"
    calls.clear()
    disabled = set_logon_task(store, str(tmp_path), False, runner=_runner(calls))
    assert disabled["ok"] is True
    assert store.get_setting("autostart") == "0"
    assert calls[0][1] == "/Delete"


def test_install_is_unsupported_off_windows(tmp_path, monkeypatch):
    monkeypatch.setattr("linkedin_easy_apply.autostart.sys.platform", "linux")
    result = install_logon_task(str(tmp_path), runner=_runner([]))
    assert result["supported"] is False
    assert result["ok"] is False
