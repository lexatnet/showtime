#!/usr/bin/env bash

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
PROJECT_DIR=$( cd -- "$SCRIPT_DIR/.." &> /dev/null && pwd )
PWD_BACKUP=$(pwd)
SCRIPT_CONFIG=$SCRIPT_DIR/config.sh
SCRIPT_CONFIG_EXAMPLE=$SCRIPT_DIR/config-example.sh

set_working_dir() {
    cd $PROJECT_DIR
}
restore_working_dir() {
    cd $PWD_BACKUP
}

load_config() {
    if [ -f $SCRIPT_CONFIG ]
    then
        source $SCRIPT_CONFIG
        config_var_names=(
            "SLIDES_SOURCE_PATH"
            "METADATA_FILE_PATH"
        )

        for var_name in ${config_var_names[@]}; do
            v="${var_name}"
            if [ -n "${!v}" ]; then
                echo "$v установлена"
            else
                echo "$v не установлена"
                echo "Проверьте содержимое файла $SCRIPT_CONFIG"
                echo "Скопируйте $SCRIPT_CONFIG_EXAMPLE и заполните данные"
                exit 1
            fi
        done
    else
        echo "Файла $SCRIPT_CONFIG не существует скопируйте $SCRIPT_CONFIG_EXAMPLE и заполните данные"
    fi
}

run_app() {
    load_config
    echo "SLIDES_SOURCE_PATH($SLIDES_SOURCE_PATH)"
    echo "METADATA_FILE_PATH($METADATA_FILE_PATH)"
    $PROJECT_DIR/dist/main \
        --source "$SLIDES_SOURCE_PATH" \
        --delay 3 \
        --slide-progress \
        --slideshow-progress \
        --metadata "$METADATA_FILE_PATH" \
        --log info
}

run_app

