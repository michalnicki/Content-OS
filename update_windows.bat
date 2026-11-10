@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo            Content OS - update
echo ==========================================
echo.

where git >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
  echo [BLAD] Git nie jest zainstalowany albo nie znajduje sie w PATH.
  echo Zainstaluj Git for Windows, np.:
  echo winget install -e --id Git.Git
  echo.
  pause
  exit /b 1
)

if not exist ".git" (
  echo [BLAD] Ten katalog nie jest klonem repozytorium GitHub.
  echo Jednorazowo sklonuj repo:
  echo git clone https://github.com/michalnicki/Content-OS.git
  echo.
  echo Potem uruchamiaj update_windows.bat z katalogu Content-OS.
  pause
  exit /b 1
)

git diff --quiet
if %ERRORLEVEL% NEQ 0 set "DIRTY=1"
git diff --cached --quiet
if %ERRORLEVEL% NEQ 0 set "DIRTY=1"

if defined DIRTY (
  echo [BLAD] Masz lokalne zmiany w plikach sledzonych przez Git.
  echo Aktualizacja zostala zatrzymana, zeby niczego nie nadpisac.
  echo.
  git status --short
  echo.
  pause
  exit /b 1
)

set "BRANCH=dev"
for /f "delims=" %%B in ('git branch --show-current') do set "CURRENT_BRANCH=%%B"
if /I not "%CURRENT_BRANCH%"=="%BRANCH%" (
  echo [BLAD] Updater dziala tylko na branchu %BRANCH%.
  echo Aktualny branch: %CURRENT_BRANCH%
  echo.
  pause
  exit /b 1
)

echo Pobieram najnowsza wersje z GitHub...
git fetch origin %BRANCH%
if %ERRORLEVEL% NEQ 0 goto :error

git merge-base --is-ancestor HEAD origin/%BRANCH%
if %ERRORLEVEL% NEQ 0 (
  echo [BLAD] Lokalny branch nie jest prostym przodkiem origin/%BRANCH%.
  echo Wymagane jest reczne sprawdzenie rozjazdu Git.
  echo.
  pause
  exit /b 1
)

git pull --ff-only origin %BRANCH%
if %ERRORLEVEL% NEQ 0 goto :error

if not exist ".venv\Scripts\python.exe" (
  echo.
  echo Brak .venv - uruchamiam pelny setup...
  call setup_windows.bat
  exit /b %ERRORLEVEL%
)

echo.
echo Aktualizuje zaleznosci...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if %ERRORLEVEL% NEQ 0 goto :error

echo.
echo [OK] Content OS jest aktualny.
echo Twoje .env, baza i pliki w secrets nie zostaly ruszone.
echo.
pause
exit /b 0

:error
echo.
echo [BLAD] Aktualizacja nie powiodla sie. Zobacz komunikat powyzej.
echo.
pause
exit /b 1
