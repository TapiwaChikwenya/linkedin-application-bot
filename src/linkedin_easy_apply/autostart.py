"""Register a Windows sign-in task so the schedule host starts without a console.

The task runs ``pythonw.exe -m linkedin_easy_apply --service`` as the current
user at logon. It does not store a password and it does not run as SYSTEM.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from linkedin_easy_apply.operator_settings import (
    SETTING_AUTOSTART,
    SETTING_AUTOSTART_ERROR,
)
from linkedin_easy_apply.store import Store

TASK_NAME = "LinkedIn Easy Apply"
Runner = Callable[..., subprocess.CompletedProcess[str]]


def windows_user_id() -> str:
    user = str(os.environ.get("USERNAME") or "").strip()
    domain = str(os.environ.get("USERDOMAIN") or "").strip()
    if domain and user:
        return domain + "\\" + user
    return user


def _xml_text(value: str) -> str:
    return (
        str(value or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_task_xml(root: str, pythonw: str, user_id: str = "") -> str:
    """Task Scheduler XML. PT0S removes the default 72-hour kill."""
    user = _xml_text(user_id)
    user_nodes = ""
    principal_user = ""
    if user:
        user_nodes = "<UserId>" + user + "</UserId>"
        principal_user = "<UserId>" + user + "</UserId>"
    return """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Start LinkedIn Easy Apply in the background at sign-in so schedule windows run without a console.</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      """ + user_nodes + """
      <Delay>PT30S</Delay>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      """ + principal_user + """
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>3</Count>
    </RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>""" + _xml_text(pythonw) + """</Command>
      <Arguments>-m linkedin_easy_apply --service</Arguments>
      <WorkingDirectory>""" + _xml_text(root) + """</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def _hidden_kwargs() -> dict[str, Any]:
    if sys.platform != "win32":
        return {}
    return {"creationflags": int(getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))}


def _run(args: list[str], runner: Runner | None = None) -> subprocess.CompletedProcess[str]:
    fn = runner or subprocess.run
    return fn(
        args,
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
        **_hidden_kwargs(),
    )


def _failure_text(completed: subprocess.CompletedProcess[str]) -> str:
    text = (completed.stderr or completed.stdout or "").strip()
    if text:
        return " ".join(text.split())[:500]
    return "schtasks exited " + str(completed.returncode)


def install_logon_task(
    root: str,
    *,
    runner: Runner | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    if sys.platform != "win32":
        return {
            "ok": False,
            "supported": False,
            "enabled": False,
            "task": TASK_NAME,
            "error": "Sign-in autostart is available on Windows.",
        }
    from linkedin_easy_apply.session import windowless_interpreter

    folder = str(Path(root).resolve())
    pythonw = windowless_interpreter(folder)
    if not os.path.isfile(pythonw):
        return {
            "ok": False,
            "supported": True,
            "enabled": False,
            "task": TASK_NAME,
            "error": "Python interpreter not found at " + pythonw,
        }
    xml_path = Path(folder) / "data" / "autostart-task.xml"
    xml_path.parent.mkdir(parents=True, exist_ok=True)
    identity = windows_user_id() if user_id is None else user_id
    xml_path.write_text(build_task_xml(folder, pythonw, identity), encoding="utf-16")
    try:
        completed = _run(
            ["schtasks", "/Create", "/TN", TASK_NAME, "/XML", str(xml_path), "/F"],
            runner,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "ok": False,
            "supported": True,
            "enabled": False,
            "task": TASK_NAME,
            "error": exc.__class__.__name__ + ": " + str(exc),
        }
    if completed.returncode != 0:
        return {
            "ok": False,
            "supported": True,
            "enabled": False,
            "task": TASK_NAME,
            "error": _failure_text(completed),
        }
    return {
        "ok": True,
        "supported": True,
        "enabled": True,
        "task": TASK_NAME,
        "error": "",
        "message": "Starts when you sign in to Windows.",
    }


def remove_logon_task(*, runner: Runner | None = None) -> dict[str, Any]:
    if sys.platform != "win32":
        return {
            "ok": False,
            "supported": False,
            "enabled": False,
            "task": TASK_NAME,
            "error": "Sign-in autostart is available on Windows.",
        }
    try:
        completed = _run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"], runner)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "ok": False,
            "supported": True,
            "enabled": True,
            "task": TASK_NAME,
            "error": exc.__class__.__name__ + ": " + str(exc),
        }
    if completed.returncode != 0:
        text = _failure_text(completed).lower()
        if "cannot find" in text or "does not exist" in text:
            return {
                "ok": True,
                "supported": True,
                "enabled": False,
                "task": TASK_NAME,
                "error": "",
                "message": "Sign-in start is off.",
            }
        return {
            "ok": False,
            "supported": True,
            "enabled": True,
            "task": TASK_NAME,
            "error": _failure_text(completed),
        }
    return {
        "ok": True,
        "supported": True,
        "enabled": False,
        "task": TASK_NAME,
        "error": "",
        "message": "Sign-in start is off.",
    }


def query_logon_task(*, runner: Runner | None = None) -> dict[str, Any]:
    if sys.platform != "win32":
        return {"supported": False, "enabled": False, "task": TASK_NAME, "error": ""}
    try:
        completed = _run(["schtasks", "/Query", "/TN", TASK_NAME, "/FO", "LIST"], runner)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "supported": True,
            "enabled": False,
            "task": TASK_NAME,
            "error": exc.__class__.__name__,
        }
    if completed.returncode != 0:
        return {"supported": True, "enabled": False, "task": TASK_NAME, "error": ""}
    return {"supported": True, "enabled": True, "task": TASK_NAME, "error": ""}


def ensure_logon_task(store: Store, root: str, *, runner: Runner | None = None) -> dict[str, Any]:
    """Install the sign-in task unless the operator turned it off."""
    if sys.platform != "win32":
        return {"ok": False, "supported": False, "skipped": True, "enabled": False}
    preference = store.get_setting(SETTING_AUTOSTART, "")
    if preference == "0":
        return {"ok": True, "supported": True, "skipped": True, "enabled": False, "task": TASK_NAME}
    result = install_logon_task(root, runner=runner)
    if result.get("ok"):
        store.set_setting(SETTING_AUTOSTART, "1")
        store.set_setting(SETTING_AUTOSTART_ERROR, "")
    else:
        store.set_setting(
            SETTING_AUTOSTART_ERROR,
            str(result.get("error") or "autostart failed")[:500],
        )
    return result


def set_logon_task(store: Store, root: str, enabled: bool, *, runner: Runner | None = None) -> dict[str, Any]:
    if enabled:
        result = install_logon_task(root, runner=runner)
        if result.get("ok"):
            store.set_setting(SETTING_AUTOSTART, "1")
            store.set_setting(SETTING_AUTOSTART_ERROR, "")
        else:
            store.set_setting(
                SETTING_AUTOSTART_ERROR,
                str(result.get("error") or "autostart failed")[:500],
            )
        return result
    result = remove_logon_task(runner=runner)
    if result.get("ok") or not result.get("supported", True):
        store.set_setting(SETTING_AUTOSTART, "0")
        if result.get("ok"):
            store.set_setting(SETTING_AUTOSTART_ERROR, "")
    else:
        store.set_setting(
            SETTING_AUTOSTART_ERROR,
            str(result.get("error") or "could not remove the sign-in task")[:500],
        )
    return result
