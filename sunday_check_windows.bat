@echo off
setlocal
cd /d "%~dp0"
echo.
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" scripts\sunday_check.py
) else if exist "venv\Scripts\python.exe" (
  "venv\Scripts\python.exe" scripts\sunday_check.py
) else (
  python scripts\sunday_check.py
)
echo.
pause
