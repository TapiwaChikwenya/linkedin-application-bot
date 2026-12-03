import subprocess
import sys

from fastapi.testclient import TestClient

from linkedin_easy_apply.dashboard.app import SERVICE_SHUTDOWN_DELAY_SEC, create_app
from linkedin_easy_apply.session import (
    DETACHED_PROCESS,
    attach_headless_stdio,
    dashboard_is_ours,
    open_operator_console,
    run_service,
    spawn_service,
    status_is_dashboard,
    wait_for_dashboard,
)
from linkedin_easy_apply.store import Store
from linkedin_easy_apply.worker import WorkerManager


class _QuietOllama:
    def status(self):
        return {"ok": True, "ready": True, "detail": "idle"}

    def stop(self):
        return {"ok": True, "message": "idle"}

    def ensure(self, wait_seconds=30.0):
        return {"ok": True, "ready": True, "detail": "idle"}


def test_status_payload_identifies_this_dashboard():
    assert status_is_dashboard({"start_contract": "Start run = Ollama + worker. Login opens Firefox."})
    assert status_is_dashboard({"start_contract": "something else"}) is False
    assert status_is_dashboard(None) is False


def test_dashboard_is_ours_requires_our_status_payload():
    assert dashboard_is_ours("127.0.0.1", 8787, probe=lambda *_args: False) is False
    assert (
        dashboard_is_ours(
            "127.0.0.1",
            8787,
            probe=lambda *_args: True,
            read=lambda *_args: {"start_contract": "Start run = Ollama + worker"},
        )
        is True
    )
    def boom(*_args):
        raise OSError("down")

    assert dashboard_is_ours("127.0.0.1", 8787, probe=lambda *_args: True, read=boom) is False


def test_spawn_service_detaches_without_a_console(tmp_path, monkeypatch):
    captured: dict = {}

    class FakeProc:
        pid = 4321

    def fake_popen(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return FakeProc()

    monkeypatch.setattr(
        "linkedin_easy_apply.session.windowless_interpreter",
        lambda _root: str(tmp_path / "pythonw.exe"),
    )
    (tmp_path / "pythonw.exe").write_bytes(b"")
    result = spawn_service(str(tmp_path), popen=fake_popen)
    assert result["ok"] is True
    assert result["pid"] == 4321
    assert captured["command"][-1] == "--service"
    assert captured["kwargs"]["stdin"] is subprocess.DEVNULL
    if sys.platform == "win32":
        assert captured["kwargs"]["creationflags"] & DETACHED_PROCESS
    else:
        assert "creationflags" not in captured["kwargs"]


def test_wait_for_dashboard_polls_until_ready():
    checks = {"n": 0}

    def probe():
        checks["n"] += 1
        return checks["n"] >= 2

    assert wait_for_dashboard(probe=probe, sleep=lambda _dt: None, timeout_sec=5) is True
    assert checks["n"] == 2


def test_open_operator_console_reuses_a_running_host(monkeypatch):
    opened = []
    monkeypatch.setattr("linkedin_easy_apply.session.dashboard_is_ours", lambda *_a, **_k: True)
    monkeypatch.setattr("linkedin_easy_apply.session.webbrowser.open", lambda url: opened.append(url))
    assert open_operator_console() == 0
    assert opened == ["http://127.0.0.1:8787"]


def test_open_operator_console_reports_a_failed_spawn(monkeypatch):
    notes = []
    monkeypatch.setattr("linkedin_easy_apply.session.dashboard_is_ours", lambda *_a, **_k: False)
    monkeypatch.setattr(
        "linkedin_easy_apply.session.spawn_service",
        lambda *_a, **_k: {"ok": False, "error": "pythonw missing"},
    )
    monkeypatch.setattr("linkedin_easy_apply.session.notify", lambda message: notes.append(message))
    assert open_operator_console() == 1
    assert notes == ["pythonw missing"]


def test_run_service_exits_when_already_listening(monkeypatch):
    monkeypatch.setattr("linkedin_easy_apply.session.dashboard_is_ours", lambda *_a, **_k: True)
    assert run_service() == 0


def test_attach_headless_stdio_gives_pythonw_a_stream(tmp_path, monkeypatch):
    from linkedin_easy_apply import session

    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    monkeypatch.setattr(session, "daily_log_path", lambda root=None: tmp_path / "day.log")
    try:
        attach_headless_stdio()
        print("headless-line")
        assert "headless-line" in (tmp_path / "day.log").read_text(encoding="utf-8")
    finally:
        session.headless = False


def test_service_routes_report_autostart_and_shutdown(tmp_path, monkeypatch):
    store = Store(str(tmp_path / "assistant.sqlite"))
    app = create_app(
        store=store,
        worker=WorkerManager(store, str(tmp_path)),
        ollama=_QuietOllama(),
        data_dir=str(tmp_path),
        host_mode="background",
    )
    stopped = []
    app.state.request_shutdown = lambda: stopped.append("down")
    monkeypatch.setattr(
        "linkedin_easy_apply.dashboard.app.SERVICE_SHUTDOWN_DELAY_SEC",
        0,
    )
    monkeypatch.setattr(
        "linkedin_easy_apply.autostart.query_logon_task",
        lambda **_kwargs: {"supported": True, "enabled": False, "task": "LinkedIn Easy Apply", "error": ""},
    )
    monkeypatch.setattr(
        "linkedin_easy_apply.autostart.set_logon_task",
        lambda *_args, **_kwargs: {
            "ok": True,
            "enabled": True,
            "supported": True,
            "message": "Starts when you sign in to Windows.",
        },
    )
    client = TestClient(app)
    status = client.get("/api/service")
    assert status.status_code == 200
    body = status.json()
    assert body["host_mode"] == "background"
    assert body["autostart"]["enabled"] is False
    saved = client.post("/api/service/autostart", json={"enabled": True})
    assert saved.status_code == 200
    assert saved.json()["enabled"] is True
    assert SERVICE_SHUTDOWN_DELAY_SEC == 0.4
    quiting = client.post("/api/service/stop")
    assert quiting.status_code == 200
    assert quiting.json()["ok"] is True
    assert stopped == ["down"]


def test_service_stop_without_a_host_callback_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "linkedin_easy_apply.autostart.query_logon_task",
        lambda **_kwargs: {"supported": False, "enabled": False, "task": "LinkedIn Easy Apply", "error": ""},
    )
    store = Store(str(tmp_path / "assistant.sqlite"))
    client = TestClient(
        create_app(
            store=store,
            worker=WorkerManager(store, str(tmp_path)),
            ollama=_QuietOllama(),
            data_dir=str(tmp_path),
        )
    )
    response = client.post("/api/service/stop")
    assert response.status_code == 409
    assert "background host" in response.json()["error"]
