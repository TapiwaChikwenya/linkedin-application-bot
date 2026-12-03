@echo off
setlocal
cd /d "%~dp0"
rem The host runs under pythonw with no console. This window exits immediately.
rem Closing the browser does not stop scheduled runs.

if not exist ".venv\Scripts\pythonw.exe" (
  echo Missing .venv. From this folder run:
  echo   python -m venv .venv
  echo   .venv\Scripts\python.exe -m pip install -e ".[dev]"
  echo.
  pause
  exit /b 1
)

wscript.exe //B //Nologo "%~dp0Start-Dashboard.vbs"
exit /b %ERRORLEVEL%
