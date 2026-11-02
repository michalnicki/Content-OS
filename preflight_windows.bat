@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%CD%"
echo.
echo ============================
echo   CONTENT OS - PREFLIGHT
echo ============================
echo.
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\preflight.py
) else if exist "venv\Scripts\python.exe" (
  "venv\Scripts\python.exe" scripts\preflight.py
) else (
  python scripts\preflight.py
)
echo.
pause
