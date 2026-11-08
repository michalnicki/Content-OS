@echo off
setlocal
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_all_windows.ps1"
set EXIT_CODE=%ERRORLEVEL%

if not "%EXIT_CODE%"=="0" (
  echo.
  echo [BLAD] Nie udalo sie uruchomic calego lokalnego stosu Content OS.
  echo Przeczytaj komunikat powyzej. Po jednorazowej konfiguracji kolejne starty sa automatyczne.
  echo.
  pause
)

exit /b %EXIT_CODE%
