@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo             Content OS - start
echo ==========================================
echo.

if not exist ".venv\Scripts\python.exe" (
  echo [BLAD] Nie znaleziono srodowiska .venv.
  echo Najpierw uruchom setup_windows.bat
  echo.
  pause
  exit /b 1
)

REM Otworz przegladarke dopiero, gdy backend faktycznie odpowiada.
start "" /b powershell -NoProfile -WindowStyle Hidden -Command ^
  "$url='http://127.0.0.1:8000'; for($i=0; $i -lt 60; $i++){ try { $r=Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 1; if($r.StatusCode -ge 200){ Start-Process $url; exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; exit 1"

echo Uruchamiam backend na http://127.0.0.1:8000
echo Nie zamykaj tego okna podczas korzystania z Content OS.
echo.

".venv\Scripts\python.exe" run.py
set EXIT_CODE=%ERRORLEVEL%

echo.
if not "%EXIT_CODE%"=="0" (
  echo [BLAD] Backend zakonczyl prace z kodem %EXIT_CODE%.
  echo Skopiuj lub zrob screenshot komunikatu powyzej.
) else (
  echo Backend zostal zatrzymany.
)
echo.
pause
exit /b %EXIT_CODE%
