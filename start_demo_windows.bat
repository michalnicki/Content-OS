@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo       Content OS - Presentation Demo
echo ==========================================
echo.
if not exist ".venv\Scripts\python.exe" (
  echo [BLAD] Nie znaleziono srodowiska .venv.
  echo Najpierw uruchom setup_windows.bat
  echo.
  pause
  exit /b 1
)

start "" /b powershell -NoProfile -WindowStyle Hidden -Command ^
  "$url='http://127.0.0.1:8000/demo'; for($i=0; $i -lt 60; $i++){ try { $r=Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 1; if($r.StatusCode -ge 200){ Start-Process $url; exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; exit 1"

echo Uruchamiam presentation demo na http://127.0.0.1:8000/demo
echo Demo nie wymaga kont, tokenow ani integracji.
echo Zamkniecie tego okna zatrzyma backend.
echo.

".venv\Scripts\python.exe" run.py
set EXIT_CODE=%ERRORLEVEL%
echo.
if not "%EXIT_CODE%"=="0" echo [BLAD] Backend zakonczyl prace z kodem %EXIT_CODE%.
pause
exit /b %EXIT_CODE%
