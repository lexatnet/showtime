#!/usr/bin/env bash
# Обёртка для совместимости: вся сборка идёт через scripts/build.py, поэтому
# в артефакт попадает зашитая версия и работает проверка --expect-version.
# Аргументы прокидываются как есть, например:
#   ./scripts/build-for-linux.sh --expect-version v0.0.4-alpha

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
PROJECT_DIR=$( cd -- "$SCRIPT_DIR/.." &> /dev/null && pwd )

cd "$PROJECT_DIR" || exit 1
pipenv run python scripts/build.py --target linux "$@"
