#!/usr/bin/env bash
# Единый гейт качества: локальный прогон и конвейер выполняют ОДИН и тот же
# набор проверок. CI (GitHub Actions, GitFlic) вызывает этот скрипт, а не
# перечисляет шаги — поэтому «локально зелено» значит то же, что «конвейер
# зелёный», а расхождение наборов ловится здесь, а не на раннере.
# Запуск: scripts/check-quality.sh
set -euo pipefail
cd "$(dirname "$0")/.."

VENV_BIN="${VENV_PATH:-.venv}/bin"
export PYTHONPATH=src

echo "==> black (формат src; тот же гейт, что в pre-commit)"
"$VENV_BIN/black" --check --line-length=88 src

echo "==> ruff (линт всего репозитория)"
"$VENV_BIN/ruff" check .

echo "==> pylint E (категория W печатается как отчёт и гейт не валит)"
# Прежние ~50 W приняты: падает только категория E. Коды pylint: 2 — ошибки,
# 4 — предупреждения. Явная проверка кода вместо `|| [ $? -eq 4 ]`: в RHS
# `$?` читается как статус предыдущей команды, и `set -e` рядом с этим
# делает шаг непредсказуемым при добавлении команд.
set +e
"$VENV_BIN/python" -m pylint src --disable=all --enable=E,W
pylint_rc=$?
set -e
if [ "$pylint_rc" -ne 0 ] && [ "$pylint_rc" -ne 4 ]; then
    echo "pylint: найдены ошибки (код $pylint_rc)" >&2
    exit "$pylint_rc"
fi

echo "==> mypy (типы)"
"$VENV_BIN/python" -m mypy src

echo "==> pylint no-name-in-module annotations (inline -> warning)"
"$VENV_BIN/python" scripts/check-pylint-annotations.py

echo "==> plan references (no Dn/An/Qn, «этап N», .plans/)"
"$VENV_BIN/python" scripts/check-plan-refs.py

echo "==> UI literals (i18n: no bare cyrillic strings)"
"$VENV_BIN/python" scripts/check-ui-literals.py

echo "==> i18n catalog (каждая строка _() есть в locale/*.po)"
"$VENV_BIN/python" scripts/check-translations.py

echo "==> docs sync (структура, крошки, ссылки, якоря, паритет ru/en, nav, хоткеи, контексты)"
# check-docs.py импортирует модули приложения: нужен PYTHONPATH=src (выше) и
# offscreen-Qt, иначе системный python3 падает на импорте PySide6.
QT_QPA_PLATFORM=offscreen "$VENV_BIN/python" scripts/check-docs.py

echo "OK"
