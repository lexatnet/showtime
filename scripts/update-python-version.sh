#!/usr/bin/env bash

set -euo pipefail

# Enforce that a version argument is passed
if [ $# -eq 0 ]; then
    echo "Error: Please provide a Python version."
    echo "Usage: $0 <version>"
    exit 1
fi


SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
PROJECT_DIR=$( cd -- "$SCRIPT_DIR/.." &> /dev/null && pwd )
PWD_BACKUP=$(pwd)
SCRIPT_CONFIG=$SCRIPT_DIR/config.sh
SCRIPT_CONFIG_EXAMPLE=$SCRIPT_DIR/config-example.sh



VERSION="$1"
FILE=".tool-versions"



set_working_dir() {
    cd $PROJECT_DIR
}
restore_working_dir() {
    cd $PWD_BACKUP
}


update_asdf_tool_versions() {
    # Update text directly via awk (safe alternative to cross-platform sed bugs)
    awk -v ver="$VERSION" '
        /^python / {print "python " ver; found=1; next} 
        {print} 
        END {if (!found) print "python " ver}
    ' "$FILE" > "${FILE}.tmp" && mv "${FILE}.tmp" "$FILE"

    echo "✅ Successfully wrote 'python $VERSION' to $FILE"
}

run_app

