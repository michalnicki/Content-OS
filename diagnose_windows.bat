@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo          Content OS - diagnostyka
echo ==========================================
echo.

echo [1] Katalog aplikacji:
echo %CD%
echo.

echo [2] Python systemowy:
where python 2>nul
python --version 2>nul
where py 2>nul
py --version 2>nul
echo.

echo [3] Python w .venv:
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" --version
  ".venv\Scripts\python.exe" -m pip --version
) else (
  echo BRAK .venv - uruchom setup_windows.bat
)
echo.

echo [4] Port 8000:
netstat -ano | findstr ":8000"
echo.

echo [5] Test importow:
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import fastapi, uvicorn, sqlalchemy, jinja2, PIL; print('Importy OK')"
)
echo.

echo [6] Test aplikacji:
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "from app.main import app; print('Content OS import OK')"
)
echo.
pause
