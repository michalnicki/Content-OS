@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo             Content OS - setup
echo ==========================================
echo.

set "PY_CMD="
where py >nul 2>nul
if %ERRORLEVEL%==0 set "PY_CMD=py"

if not defined PY_CMD (
  where python >nul 2>nul
  if %ERRORLEVEL%==0 set "PY_CMD=python"
)

if not defined PY_CMD (
  echo [BLAD] Python nie jest zainstalowany albo nie znajduje sie w PATH.
  echo Zainstaluj Python 3.12 i uruchom ten plik ponownie.
  echo.
  pause
  exit /b 1
)

%PY_CMD% --version
if %ERRORLEVEL% NEQ 0 (
  echo [BLAD] Nie mozna uruchomic Pythona.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo.
  echo Tworze srodowisko .venv...
  %PY_CMD% -m venv .venv
  if %ERRORLEVEL% NEQ 0 goto :error
)

echo.
echo Aktualizuje pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if %ERRORLEVEL% NEQ 0 goto :error

echo.
echo Instaluje zaleznosci...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if %ERRORLEVEL% NEQ 0 goto :error

if not exist ".env" if exist ".env.example" copy ".env.example" ".env" >nul
if not exist "secrets" mkdir "secrets"
if not exist "secrets\accounts.json" if exist "secrets\accounts.example.json" copy "secrets\accounts.example.json" "secrets\accounts.json" >nul

echo.
echo [OK] Instalacja zakonczona poprawnie.
echo Teraz uruchom start_windows.bat
echo.
pause
exit /b 0

:error
echo.
echo [BLAD] Instalacja nie powiodla sie. Zobacz komunikat powyzej.
echo.
pause
exit /b 1
