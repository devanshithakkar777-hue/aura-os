@echo off
REM Starts AURA Core (FastAPI) on http://127.0.0.1:8765 using the repo's .venv
cd /d "%~dp0\.."
if not exist .venv\Scripts\python.exe (
  echo Run scripts\setup_windows.ps1 first.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m backend
