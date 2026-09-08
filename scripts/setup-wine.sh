#!/usr/bin/env bash
# Настройка wine-префикса для кросс-сборки showtime под windows с linux.
#
# Что делает:
#   1. создаёт отдельный wine-префикс (~/.showtime-wine, не трогает ~/.wine)
#   2. скачивает и устанавливает python внутрь префикса
#   3. ставит pip (распаковкой wheel: ensurepip падает на wine 9 из-за
#      нереализованного KERNEL32.CopyFile2)
#   4. ставит pyinstaller
#
# После успешного запуска сборка под windows делается так:
#   pipenv run python scripts/build.py --target windows
#
# Переопределяемые переменные окружения:
#   SHOWTIME_WINE_PYTHON_VERSION  версия python для windows (по умолчанию 3.13.7;
#                                 3.14 НЕ ставится на wine 9 — CopyFile2 не реализован)
#   SHOWTIME_WINE_PREFIX          путь префикса (по умолчанию ~/.showtime-wine)
#
# Идемпотентен: повторный запуск пропускает уже выполненные шаги.
#
# ВАЖНО: 3.13.7 vs 3.14.5 проекта — marshmallow/pyside6/wakepy совместимы
# с 3.13; requirements берутся из Pipfile через pipenv requirements.

set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)
PROJECT_DIR=$(cd -- "$SCRIPT_DIR/.." &>/dev/null && pwd)

PYTHON_VERSION="${SHOWTIME_WINE_PYTHON_VERSION:-3.13.7}"
PYTHON_DIR="C:\\Python${PYTHON_VERSION//./}"
WINEPREFIX="${SHOWTIME_WINE_PREFIX:-$HOME/.showtime-wine}"
TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT

export WINEPREFIX
export WINEDEBUG=-all

log() { echo "[wine-setup] $*"; }

require_wine() {
    if ! command -v wine >/dev/null 2>&1; then
        echo "wine не найден. Установите: sudo apt install wine" >&2
        exit 1
    fi
}

wine_python() {
    wine "$PYTHON_DIR\\python.exe" "$@"
}

prefix_exists() {
    [ -f "$WINEPREFIX/system.reg" ]
}

python_installed() {
    wine_python --version >/dev/null 2>&1
}

pip_installed() {
    wine_python -m pip --version >/dev/null 2>&1
}

pyinstaller_installed() {
    wine_python -m PyInstaller --version >/dev/null 2>&1
}

init_prefix() {
    if prefix_exists; then
        log "префикс $WINEPREFIX уже существует — пропускаю init"
        return
    fi
    log "создаю wine-префикс $WINEPREFIX ..."
    wineboot --init >/dev/null 2>&1 || true
    # дождаться завершения инициализации
    wineserver --wait 2>/dev/null || true
    log "префикс создан"
}

install_python() {
    if python_installed; then
        log "python уже установлен ($(wine_python --version 2>/dev/null | tr -d '\r'))"
        return
    fi
    local installer_url="https://www.python.org/ftp/python/${PYTHON_VERSION}/python-${PYTHON_VERSION}-amd64.exe"
    log "скачиваю python $PYTHON_VERSION ..."
    curl -sSL -o "$TMP_DIR/python-installer.exe" "$installer_url"

    log "устанавливаю python в $PYTHON_DIR ..."
    # /quiet — без GUI; TargetDir — фиксированный путь; без launcher
    wine "$TMP_DIR/python-installer.exe" \
        /quiet \
        InstallAllUsers=0 \
        TargetDir="$PYTHON_DIR" \
        Include_launcher=0 \
        Include_test=0 \
        AssociateFiles=0 \
        Shortcuts=0 \
        >/dev/null 2>&1 || true
    wineserver --wait 2>/dev/null || true

    if ! python_installed; then
        echo "установка python не удалась (см. лог wine; на wine < 9 python 3.12+ может не ставиться)" >&2
        exit 1
    fi
    log "python установлен: $(wine_python --version 2>/dev/null | tr -d '\r')"
}

install_pip() {
    if pip_installed; then
        log "pip уже установлен"
        return
    fi
    log "ставлю pip (распаковкой wheel; ensurepip падает на wine 9 из-за CopyFile2)"
    # надёжный путь: скачать wheel pip хост-python и распаковать в site-packages
    python3 -m pip download pip --dest "$TMP_DIR" -q
    local pip_wheel
    pip_wheel=$(ls "$TMP_DIR"/pip-*.whl | head -1)
    wine_python -m zipfile -e "$(winepath -w "$pip_wheel")" \
        "$PYTHON_DIR\\Lib\\site-packages\\"
    if ! pip_installed; then
        echo "установка pip не удалась" >&2
        exit 1
    fi
    log "pip установлен: $(wine_python -m pip --version 2>/dev/null | tr -d '\r')"
}

install_pyinstaller() {
    if pyinstaller_installed; then
        log "pyinstaller уже установлен"
        return
    fi
    log "ставлю pyinstaller (это может занять несколько минут) ..."
    wine_python -m pip install --quiet pyinstaller
    log "pyinstaller: $(wine_python -m PyInstaller --version 2>/dev/null | tr -d '\r')"
}

install_project_deps() {
    log "ставлю зависимости проекта в wine-python (Pillow, PySide6, wakepy, marshmallow) ..."
    # генерируем requirements из Pipfile хост-pipenv'ом и ставим в wine-python
    pipenv requirements >/dev/null 2>&1 >"$TMP_DIR/requirements.txt" \
        || pipenv run pipenv requirements >"$TMP_DIR/requirements.txt"
    wine_python -m pip install --quiet -r "$TMP_DIR/requirements.txt"
    log "зависимости проекта установлены"
}

install_icu_dlls() {
    # wine < 11 не содержит icuuc.dll/icuin.dll, а Qt6Core.dll (PySide6) их требует.
    # Берём ICU DLL из релиза FaithLife-Community/icu и кладём в system32 префикса.
    local system32="$WINEPREFIX/drive_c/windows/system32"
    if [ -f "$system32/icuuc.dll" ]; then
        log "ICU DLL уже установлены"
        return
    fi
    log "ставлю ICU DLL (icuuc/icuin/icu) в system32 префикса ..."
    curl -sSL -o "$TMP_DIR/icu-win.tar.gz" \
        "https://github.com/FaithLife-Community/icu/releases/download/72.1-custom%2B4/icu-win.tar.gz"
    mkdir -p "$TMP_DIR/icu"
    tar xzf "$TMP_DIR/icu-win.tar.gz" -C "$TMP_DIR/icu" --no-same-owner
    cp "$TMP_DIR/icu/windows/system32/icuuc.dll" "$system32/"
    cp "$TMP_DIR/icu/windows/system32/icuin.dll" "$system32/"
    cp "$TMP_DIR/icu/windows/system32/icu.dll" "$system32/"
    log "ICU DLL установлены"
}

verify() {
    log "проверка окружения ..."
    python_installed || { echo "python недоступен" >&2; exit 1; }
    pip_installed || { echo "pip недоступен" >&2; exit 1; }
    pyinstaller_installed || { echo "pyinstaller недоступен" >&2; exit 1; }
    log "OK: python, pip и pyinstaller доступны в префиксе $WINEPREFIX"
    log "теперь можно собрать под windows: pipenv run python scripts/build.py --target windows"
}

require_wine
init_prefix
install_python
install_pip
install_pyinstaller
install_project_deps
install_icu_dlls
verify
