@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo             Content OS - start
echo ==========================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_content_os_windows.ps1"
set EXIT_CODE=%ERRORLEVEL%

echo.
if not "%EXIT_CODE%"=="0" (
  echo [BLAD] Content OS nie zostal bezpiecznie uruchomiony.
  echo Skopiuj komunikat powyzej i sprawdz wskazany port oraz PID.
  echo.
  pause
)
exit /b %EXIT_CODE%
