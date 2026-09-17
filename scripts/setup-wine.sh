#!/usr/bin/env bash
# Настройка wine-окружения для кросс-сборки showtime под windows с linux.
#
# Режимы (SHOWTIME_WINE_VERSION):
#   11 (по умолчанию) — wine 11 из winehq БЕЗ sudo (скачивание .deb,
#      dpkg -x в ~/wine110). Нужен для зависимостей с C-расширениями
#      (aubio): builtin ucrtbase wine 9 не реализует часть CRT (crealf).
#      Python ставится embeddable-zip'ом (MSI-инсталлятор — 32-битный PE —
#      в new-wow64 wine 11 не стартует), pip — get-pip.py. ICU DLL не
#      нужны: wine 11 содержит их сам.
#   9  — системный wine (sudo apt install wine). Python — MSI-инсталлятор,
#      pip — распаковкой wheel (ensurepip падает на wine 9: KERNEL32.CopyFile2
#      не реализован), ICU DLL ставятся отдельно (wine 9 их не содержит).
#
# Что делает:
#   1. обеспечивает wine выбранной версии (11 — без sudo) и использует
#      ЕГО wineboot/wine/wineserver/winepath (первым в PATH)
#   2. создаёт отдельный wine-префикс (системный ~/.wine не трогается);
#      для wine 11 — фикс new-wow64: ntdll.dll копируется в syswow64
#   3. устанавливает python 3.13 внутрь префикса (см. режимы выше)
#   4. ставит pip
#   5. ставит pyinstaller и зависимости проекта
#
# После успешного запуска сборка под windows делается так (export'ы
# выводятся скриптом в конце):
#   pipenv run python scripts/build.py --target windows
#
# Переопределяемые переменные окружения:
#   SHOWTIME_WINE_VERSION         версия wine: 11 (по умолчанию) или 9
#   SHOWTIME_WINE_PYTHON_VERSION  версия python для windows (по умолчанию
#                                 3.13.7; 3.14 НЕ ставится — см. грабли в
#                                 docs/dev/build)
#   SHOWTIME_WINE_PREFIX          путь префикса (11: ~/wine110-prefix,
#                                 9: ~/.showtime-wine)
#   SHOWTIME_WINE110_DIR          каталог wine 11 (по умолчанию ~/wine110)
#   SHOWTIME_WINE_WINEHQ_VERSION  версия пакета winehq для wine 11
#                                 (по умолчанию 11.17~noble-1)
#
# Идемпотентен: повторный запуск пропускает уже выполненные шаги.
#
# ВАЖНО: 3.13.7 vs 3.14.5 проекта — marshmallow/pyside6/wakepy совместимы
# с 3.13; requirements берутся из Pipfile через pipenv requirements.
# Подробности и грабли — docs/dev/build/index.md.

set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)
PROJECT_DIR=$(cd -- "$SCRIPT_DIR/.." &>/dev/null && pwd)

WINE_VERSION="${SHOWTIME_WINE_VERSION:-11}"
PYTHON_VERSION="${SHOWTIME_WINE_PYTHON_VERSION:-3.13.7}"
# каталог python — по major.minor (C:\Python313): build.py жёстко ждёт
# C:\Python313\python.exe, полный номер версии в имени ломает сборку
PY_VER_NODOT="${PYTHON_VERSION%.*}"          # 3.13.7 -> 3.13
PY_VER_NODOT="${PY_VER_NODOT//./}"           # 3.13   -> 313
PYTHON_DIR="C:\\Python${PY_VER_NODOT}"

WINE110_DIR="${SHOWTIME_WINE110_DIR:-$HOME/wine110}"
WINEHQ_PACKAGE_VERSION="${SHOWTIME_WINE_WINEHQ_VERSION:-11.17~noble-1}"
WINE110_BIN_DIR="$WINE110_DIR/opt/opt/wine-devel/bin"

if [ "$WINE_VERSION" = "11" ]; then
    WINEPREFIX="${SHOWTIME_WINE_PREFIX:-$HOME/wine110-prefix}"
else
    WINEPREFIX="${SHOWTIME_WINE_PREFIX:-$HOME/.showtime-wine}"
fi

TMP_DIR=$(mktemp -d)
trap 'rm -rf "$TMP_DIR"' EXIT

export WINEPREFIX
export WINEDEBUG=-all
# PROJECT_DIR: используется в install_project_deps (pipenv из корня проекта)
export PROJECT_DIR

log() { echo "[wine-setup] $*"; }
die() { echo "[wine-setup] $*" >&2; exit 1; }

require_tool() {
    if ! command -v "$1" >/dev/null 2>&1; then
        die "не найден '$1' — установите его и повторите запуск"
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

# ------------------------------- wine ------------------------------------

require_wine_system() {
    if ! command -v wine >/dev/null 2>&1; then
        die "wine не найден. Установите: sudo apt install wine (или SHOWTIME_WINE_VERSION=11)"
    fi
}

install_wine11() {
    local wine_bin="$WINE110_BIN_DIR/wine"
    if [ -x "$wine_bin" ]; then
        return
    fi
    log "wine 11 не найден в $WINE110_DIR — скачиваю winehq .deb без sudo ..."
    require_tool curl
    require_tool dpkg
    mkdir -p "$WINE110_DIR"
    # '~' в имени пакета в URL кодируется как %7E
    local encoded="${WINEHQ_PACKAGE_VERSION//\~/%7E}"
    local base="https://dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine"
    curl -sSL -o "$WINE110_DIR/wine-devel-amd64.deb" \
        "$base/wine-devel-amd64_${encoded}_amd64.deb"
    curl -sSL -o "$WINE110_DIR/wine-devel.deb" \
        "$base/wine-devel_${encoded}_amd64.deb"
    dpkg -x "$WINE110_DIR/wine-devel-amd64.deb" "$WINE110_DIR"
    dpkg -x "$WINE110_DIR/wine-devel.deb" "$WINE110_DIR"
    [ -x "$wine_bin" ] || die "dpkg -x не дал $wine_bin — проверьте пакет $WINEHQ_PACKAGE_VERSION"
    log "wine распакован в $WINE110_DIR"
}

ensure_wine() {
    if [ "$WINE_VERSION" = "9" ]; then
        require_wine_system
    else
        install_wine11
        # wineboot/wine/wineserver/winepath — только от wine 11
        case ":$PATH:" in
            *":$WINE110_BIN_DIR:"*) ;;
            *) export PATH="$WINE110_BIN_DIR:$PATH" ;;
        esac
    fi
    local detected
    detected=$(wine --version 2>/dev/null || true)
    [ -n "$detected" ] || die "wine не запускается (PATH/установка)"
    case "$detected" in
        wine-"$WINE_VERSION".*) ;;
        *) die "ожидался wine $WINE_VERSION, найден: $detected
(смешивание wine одного бинаря с префиксом другого даёт загадочные падения —
 см. docs/dev/build, грабля 11)" ;;
    esac
    log "wine: $detected"
}

# ------------------------------ префикс ----------------------------------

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

fix_syswow64() {
    # new-wow64 wine 11: wineboot создаёт только system32, а запуск любого
    # PE ищет syswow64\ntdll.dll -> c0000135. Обход: скопировать ntdll.
    local syswow64="$WINEPREFIX/drive_c/windows/syswow64"
    local system32="$WINEPREFIX/drive_c/windows/system32"
    if [ -f "$syswow64/ntdll.dll" ] || [ ! -f "$system32/ntdll.dll" ]; then
        return
    fi
    mkdir -p "$syswow64"
    cp "$system32/ntdll.dll" "$syswow64/ntdll.dll"
    log "new-wow64: ntdll.dll скопирован в syswow64"
}

# ------------------------------- python ----------------------------------

install_python() {
    if python_installed; then
        log "python уже установлен ($(wine_python --version 2>/dev/null | tr -d '\r'))"
        return
    fi
    if [ "$WINE_VERSION" = "11" ]; then
        install_python_embedded
    else
        install_python_msi
    fi
    if ! python_installed; then
        die "установка python не удалась (см. лог wine; на wine < 9 python 3.12+ может не ставиться)"
    fi
    log "python установлен: $(wine_python --version 2>/dev/null | tr -d '\r')"
}

install_python_msi() {
    local installer_url="https://www.python.org/ftp/python/${PYTHON_VERSION}/python-${PYTHON_VERSION}-amd64.exe"
    log "скачиваю python $PYTHON_VERSION (MSI-инсталлятор) ..."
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
}

install_python_embedded() {
    log "распаковываю python $PYTHON_VERSION (embeddable zip) в $PYTHON_DIR ..."
    require_tool unzip
    curl -sSL -o "$TMP_DIR/python-embed.zip" \
        "https://www.python.org/ftp/python/${PYTHON_VERSION}/python-${PYTHON_VERSION}-embed-amd64.zip"
    local dest="$WINEPREFIX/drive_c/Python${PYTHON_VERSION//./}"
    mkdir -p "$dest"
    unzip -oq "$TMP_DIR/python-embed.zip" -d "$dest"
    # включить site-packages: pip ставит пакеты именно туда
    sed -i 's/^#import site/import site/' "$dest/python${PY_VER_NODOT}._pth"
    grep -q '^import site' "$dest/python${PY_VER_NODOT}._pth" \
        || die "не удалось включить 'import site' в python${PY_VER_NODOT}._pth"
}

install_pip() {
    if pip_installed; then
        log "pip уже установлен"
        return
    fi
    if [ "$WINE_VERSION" = "11" ]; then
        log "ставлю pip (get-pip.py; MSI/Scripts-пути в new-wow64 не работают) ..."
        curl -sSL -o "$TMP_DIR/get-pip.py" https://bootstrap.pypa.io/get-pip.py
        wine_python "$(winepath -w "$TMP_DIR/get-pip.py")" \
            --no-warn-script-location >/dev/null 2>&1
    else
        log "ставлю pip (распаковкой wheel; ensurepip падает на wine 9 из-за CopyFile2)"
        # надёжный путь: скачать wheel pip хост-python и распаковать в site-packages
        python3 -m pip download pip --dest "$TMP_DIR" -q
        local pip_wheel
        pip_wheel=$(ls "$TMP_DIR"/pip-*.whl | head -1)
        wine_python -m zipfile -e "$(winepath -w "$pip_wheel")" \
            "$PYTHON_DIR\\Lib\\site-packages\\"
    fi
    if ! pip_installed; then
        die "установка pip не удалась"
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
    log "ставлю зависимости проекта в wine-python (Pillow, PySide6, wakepy, marshmallow, numpy, aubio) ..."
    # генерируем requirements из Pipfile хост-pipenv'ом и ставим в wine-python
    pipenv requirements >/dev/null 2>&1 >"$TMP_DIR/requirements.txt" \
        || pipenv run pipenv requirements >"$TMP_DIR/requirements.txt"
    wine_python -m pip install --quiet -r "$TMP_DIR/requirements.txt"
    log "зависимости проекта установлены"
}

install_icu_dlls() {
    if [ "$WINE_VERSION" != "9" ]; then
        log "wine 11 содержит ICU DLL — шаг пропущен"
        return
    fi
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
    python_installed || die "python недоступен"
    pip_installed || die "pip недоступен"
    pyinstaller_installed || die "pyinstaller недоступен"
    log "OK: wine $(wine --version 2>/dev/null | tr -d '\r'), python, pip и pyinstaller доступны в префиксе $WINEPREFIX"
    log "теперь можно собрать под windows:"
    if [ "$WINE_VERSION" = "11" ]; then
        log "  export SHOWTIME_WINE_PREFIX=$WINEPREFIX"
        log "  export PATH=\"$WINE110_BIN_DIR:\$PATH\"   # wine 11 первым в PATH"
    fi
    log "  pipenv run python scripts/build.py --target windows"
}

ensure_wine
init_prefix
fix_syswow64
install_python
install_pip
install_pyinstaller
install_project_deps
install_icu_dlls
verify
