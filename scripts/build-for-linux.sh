#!/usr/bin/env bash

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
PROJECT_DIR=$( cd -- "$SCRIPT_DIR/.." &> /dev/null && pwd )
PWD_BACKUP=$(pwd)

set_working_dir() {
    cd $PROJECT_DIR
}
restore_working_dir() {
    cd $PWD_BACKUP
}

build_app() {
    set_working_dir
    pipenv run pyinstaller --onefile --name showtime src/main.py
    restore_working_dir
}

build_app