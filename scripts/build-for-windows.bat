#!/usr/bin/env bash

set "SCRIPT_DIR=%~dp0."
echo "SCRIPT_DIR=%SCRIPT_DIR%"
set "PROJECT_DIR=%SCRIPT_DIR%\.."
echo "PROJECT_DIR=%PROJECT_DIR%"
set "PWD_BACKUP=%cd%"
echo "PWD_BACKUP=%PWD_BACKUP%"

:set_working_dir
    cd "%PROJECT_DIR%"
EXIT /B 0

:restore_working_dir
    cd "%PWD_BACKUP%"
EXIT /B 0


:build_app
    call :set_working_dir
    pipenv run pyinstaller --onefile --name showtime.exe src/main.py
    call :restore_working_dir
EXIT /B 0

call :build_app