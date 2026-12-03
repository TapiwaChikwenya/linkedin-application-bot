"""Background host for the operator console and schedule loop.

The schedule cannot depend on a console window staying open. On Windows the
launcher starts ``pythonw.exe --service`` detached from any console, then
opens the browser and exits. Closing the browser leaves the host running.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Callable
from typing import Any

from linkedin_easy_apply.runlog import daily_log_path, project_root

# Detach from the parent console and from a job object that would die with it.
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000
CREATE_NO_WINDOW = 0x08000000

CONSOLE_URL = "http://127.0.0.1:8787"
READY_TIMEOUT_SEC = 60.0
headless = False

PopenFn = Callable[..., Any]
ProbeFn = Callable[[str, int], bool]
ReadFn = Callable[[str, int], dict[str, Any]]


def attach_headless_stdio(root: str | None = None) -> None:
    """Give pythonw a real stdout/stderr so print() does not crash at startup."""
    global headless
    missing = sys.stdout is None or sys.stderr is None
    headless = missing
    if not missing:
        return
    path = daily_log_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a", encoding="utf-8", errors="replace", buffering=1)  # noqa: SIM115
    if sys.stdout is None:
        sys.stdout = handle
    if sys.stderr is None:
        sys.stderr = handle


def windowless_interpreter(root: str) -> str:
    """Prefer pythonw so the host has no console. Fall back to python.exe."""
    from linkedin_easy_apply.worker import resolve_worker_python

    executable = resolve_worker_python(root)
    if sys.platform == "win32":
        pythonw = os.path.join(os.path.dirname(executable), "pythonw.exe")
        if os.path.isfile(pythonw):
            return pythonw
    return executable


def status_is_dashboard(payload: dict[str, Any] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    return "Start run = Ollama + worker" in str(payload.get("start_contract") or "")


def _read_status(host: str, port: int) -> dict[str, Any]:
    url = "http://" + host + ":" + str(int(port)) + "/api/status"
    with urllib.request.urlopen(url, timeout=1.5) as response:
        raw = response.read()
    payload = json.loads(raw.decode("utf-8", errors="replace") or "{}")
    if not isinstance(payload, dict):
        return {}
    return payload


def dashboard_is_ours(
    host: str = "127.0.0.1",
    port: int = 8787,
    *,
    probe: ProbeFn | None = None,
    read: ReadFn | None = None,
) -> bool:
    """True when this app is already answering on the operator port."""
    from linkedin_easy_apply.dashboard.bind import port_is_open

    check = probe or port_is_open
    if not check(host, port):
        return False
    reader = read or _read_status
    try:
        payload = reader(host, port)
    except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError, TimeoutError):
        return False
    return status_is_dashboard(payload)


def _creation_flags(breakaway: bool) -> int:
    flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    if breakaway:
        flags |= CREATE_BREAKAWAY_FROM_JOB
    return flags


def spawn_service(
    root: str | None = None,
    *,
    popen: PopenFn | None = None,
) -> dict[str, Any]:
    """Start the host detached. The parent may exit without killing it."""
    folder = root or project_root()
    interpreter = windowless_interpreter(folder)
    if not os.path.isfile(interpreter):
        return {
            "ok": False,
            "error": "Python interpreter not found at " + interpreter + ". Create .venv in the project folder.",
        }
    from linkedin_easy_apply.worker import worker_launch_env

    command = [interpreter, "-m", "linkedin_easy_apply", "--service"]
    env = worker_launch_env(folder)
    launcher = popen or subprocess.Popen
    kwargs: dict[str, Any] = {
        "cwd": folder,
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    attempts = (True, False) if sys.platform == "win32" else (False,)
    last_error = ""
    for breakaway in attempts:
        if sys.platform == "win32":
            kwargs["creationflags"] = _creation_flags(breakaway)
        elif "creationflags" in kwargs:
            kwargs.pop("creationflags", None)
        try:
            process = launcher(command, **kwargs)
        except OSError as exc:
            last_error = exc.__class__.__name__ + ": " + str(exc)
            continue
        return {"ok": True, "pid": int(getattr(process, "pid", 0) or 0), "command": command}
    return {"ok": False, "error": last_error or "Could not start the background service."}


def wait_for_dashboard(
    host: str = "127.0.0.1",
    port: int = 8787,
    *,
    timeout_sec: float = READY_TIMEOUT_SEC,
    probe: Callable[[], bool] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> bool:
    check = probe or (lambda: dashboard_is_ours(host, port))
    pause = sleep or time.sleep
    deadline = time.time() + max(0.0, timeout_sec)
    while True:
        if check():
            return True
        if time.time() >= deadline:
            return False
        pause(0.25)


def notify(message: str) -> None:
    """Surface a startup failure. A hidden pythonw process has no console to read."""
    text = str(message or "").strip() or "Easy Apply could not start."
    try:
        print(text, file=sys.stderr)
    except (AttributeError, OSError, ValueError):
        pass
    if not headless or sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "Easy Apply", 0x10)
    except (AttributeError, OSError):
        return


def open_operator_console() -> int:
    """Ensure the background host is up, open the browser, and return."""
    from linkedin_easy_apply.dashboard.app import HOST, PORT
    from linkedin_easy_apply.runlog import event

    root = project_root()
    os.chdir(root)
    if dashboard_is_ours(HOST, PORT):
        webbrowser.open(CONSOLE_URL)
        return 0
    event("launching background service")
    launched = spawn_service(root)
    if not launched.get("ok"):
        notify(str(launched.get("error") or "Could not start the background service."))
        return 1
    if not wait_for_dashboard(HOST, PORT):
        log_path = daily_log_path(root)
        notify(
            "Easy Apply did not open "
            + CONSOLE_URL
            + ". See "
            + str(log_path)
            + "."
        )
        return 1
    webbrowser.open(CONSOLE_URL)
    return 0


def run_service() -> int:
    """Long-lived host. A second start exits when this app is already listening."""
    from linkedin_easy_apply.dashboard.app import HOST, PORT, run_dashboard
    from linkedin_easy_apply.runlog import event

    root = project_root()
    os.chdir(root)
    if dashboard_is_ours(HOST, PORT):
        event("service already running")
        return 0
    return run_dashboard(open_browser=False, host_mode="background")
