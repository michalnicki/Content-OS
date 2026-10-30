@echo off
setlocal
cd /d "%~dp0"
if not exist ".env" (
  copy ".env.example" ".env" >nul
)
echo Otwieram plik .env.
echo Wklej klucz po OPENAI_API_KEY= i zapisz plik.
echo Potem uruchom ponownie start_windows.bat.
echo.
notepad ".env"
