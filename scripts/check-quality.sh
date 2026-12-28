#!/usr/bin/env bash
# Единая проверка качества: pylint (E/W) + mypy + ruff + i18n-проверки.
# Запуск: scripts/check-quality.sh
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> pylint (E,W)"
VENV_BIN="${VENV_PATH:-.venv}/bin"
# базовые ~50 W приняты; pylint — отчёт, падение только при новых E
"$VENV_BIN/python" -m pylint src --disable=all --enable=E,W || [ $? -eq 4 ]
echo "==> mypy"
PYTHONPATH=src "$VENV_BIN/python" -m mypy src
echo "==> pylint no-name-in-module annotations (inline -> warning)"
"$VENV_BIN/python" scripts/check-pylint-annotations.py
echo "==> ruff"
"$VENV_BIN/ruff" check .
echo "==> plan references (no Dn/An/Qn, «этап N», .plans/)"
"$VENV_BIN/python" scripts/check-plan-refs.py
echo "==> UI literals (i18n: no bare cyrillic strings)"
"$VENV_BIN/python" scripts/check-ui-literals.py
echo "OK"
