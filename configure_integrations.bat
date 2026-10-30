@echo off
cd /d %~dp0
if not exist .env copy .env.example .env >nul
if not exist secrets mkdir secrets
if not exist secrets\accounts.json if exist secrets\accounts.example.json copy secrets\accounts.example.json secrets\accounts.json >nul
start notepad .env
start notepad secrets\accounts.json
start explorer secrets
exit /b 0
