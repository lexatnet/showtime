@echo off
rem Сборка showtime под windows (native).
rem Запуск из корня проекта: scripts\build-for-windows.bat

set "SCRIPT_DIR=%~dp0"
set "PROJECT_DIR=%SCRIPT_DIR%.."
set "PWD_BACKUP=%cd%"

cd /d "%PROJECT_DIR%"

pipenv run python scripts\build.py --target windows
set "BUILD_EXIT=%ERRORLEVEL%"

cd /d "%PWD_BACKUP%"
EXIT /B %BUILD_EXIT%
