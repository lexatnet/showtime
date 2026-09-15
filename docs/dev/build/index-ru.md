[Language](index.md)
[Разработка](../index-ru.md) >
[Сборка (Build)](index-ru.md)


# Сборка (Build)

Проект собирается в **один исполняемый файл** (onefile) через PyInstaller.

- Для linux: `dist/showtime-<версия>.linux.x64.bin`
- Для windows: `dist/showtime-<версия>.windows.x64.exe`

## Обзор инструментов

| Инструмент | Назначение |
|---|---|
| `scripts/build.py` | Единая точка сборки: нативно или через wine |
| `scripts/setup-wine.sh` | Настройка wine-префикса для кросс-сборки windows-версии с linux |
| `scripts/build-for-linux.sh` | Обёртка для совместимости (linux, нативно) |
| `scripts/build-for-windows.bat` | Обёртка для совместимости (windows, нативно) |
| `tests/test_build.py` | Юнит-тесты логики сборки + smoke-тесты артефактов |

## Что происходит при сборке

1. `build.py` определяет целевую платформу (`--target`, по умолчанию текущая ОС)
2. Запускает PyInstaller `--onefile` с точкой входа `src/main.py`:
   - linux → нативный python из venv
   - windows на windows → нативный python
   - windows на linux → wine-префикс (см. ниже)
3. Готовый бинарник копируется в `dist/` с версионированным именем.
   Версия берётся из `git describe --tags --match=v*` (например
   `0.0.1-alpha-39-g8bfcb2c`); без тега — `dev`.
4. Рядом остаются служебные `dist/showtime(.exe)` (без версии) — это
   выход PyInstaller, из которого делается копия.

Зависимости для PyInstaller берутся из окружения, в котором он запущен:
на linux — из pipenv-venv (`pipenv install --dev`), в wine — из
wine-python (см. `scripts/setup-wine.sh`).

## Быстрая сборка

```bash
pipenv install --dev          # один раз
pipenv run python scripts/build.py                # для текущей ОС
pipenv run python scripts/build.py --target linux
pipenv run python scripts/build.py --target windows
```

Флаг `--no-rename` — собрать без версионированной копии (оставить
только `dist/showtime(.exe)`).

## Сборка для linux

На linux-машине:

```bash
pipenv run python scripts/build.py --target linux
# или обёртка
./scripts/build-for-linux.sh
```

Требования: python 3.14, pipenv, `pipenv install --dev`.

## Сборка для windows

### Вариант 1: на windows-машине (рекомендуется для релизов)

1. Установить python (3.13+; проект разрабатывается на 3.14) и pipenv.
2. Клонировать репозиторий, затем:

   ```bat
   pipenv install --dev
   pipenv run python scripts\build.py --target windows
   ```

3. Готовый артефакт: `dist\showtime-<версия>.windows.x64.exe`.

Тот же путь через обёртку: `scripts\build-for-windows.bat` (cmd).

> На windows python может быть 3.13 — код совместим (см. примечание
> о строковых аннотациях ниже).

### Вариант 2: кросс-сборка с linux через wine

Wine-сборка выполняется python 3.13 внутри wine-префикса. Всё
окружение настраивается одним скриптом:

```bash
./scripts/setup-wine.sh
```

Скрипт идемпотентен (повторный запуск пропускает готовые шаги) и:

1. Создаёт отдельный wine-префикс `~/.showtime-wine` (системный
   `~/.wine` не трогается).
2. Устанавливает python 3.13.7 (тихая установка с python.org).
   Python 3.14 на wine 9 **не ставится** — wine 9 не реализует
   `KERNEL32.CopyFile2`, installer аварийно завершается.
3. Устанавливает pip. Стандартный `ensurepip` на wine 9 падает по той
   же причине (`CopyFile2`), поэтому скрипт скачивает wheel pip
   хост-python и распаковывает его в site-packages wine-python.
4. Устанавливает pyinstaller.
5. Ставит зависимости проекта: генерирует requirements из Pipfile
   (`pipenv requirements`) и устанавливает в wine-python.
6. Устанавливает ICU DLL (`icuuc.dll`, `icuin.dll`, `icu.dll`):
   wine < 11 их не содержит, а Qt6Core.dll из PySide6 без них не
   загружается. DLL берутся из релиза
   [FaithLife-Community/icu](https://github.com/FaithLife-Community/icu/releases)
   и кладутся в `system32` префикса.

После настройки собрать:

```bash
pipenv run python scripts/build.py --target windows
```

Проверить префикс отдельно:

```bash
./scripts/setup-wine.sh   # повторный запуск выведет статус каждого шага
```

#### Вариант 2а: wine 11 без sudo (для зависимостей с C-расширениями)

Начиная с audio_stream (aubio) системного wine 9 недостаточно: его
builtin `ucrtbase.dll` — это заглушки для части CRT-функций. При импорте
нативного расширения aubio pyinstaller-дети падают:
`unimplemented function ucrtbase.dll.crealf`. Лечится wine ≥ 11
(реализует недостающую CRT-математику). На Ubuntu 24.04 в apt только
wine 9; wine 11 ставится из winehq **без sudo**:

```bash
mkdir -p ~/wine110 && cd ~/wine110
# .deb из winehq: base URL — dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/
curl -sSL -O "https://dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/wine-devel-amd64_11.17~noble-1_amd64.deb"
curl -sSL -O "https://dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/wine-devel_11.17~noble-1_amd64.deb"
dpkg -x wine-devel-amd64_11.17*.deb .
dpkg -x wine-devel_11.17*.deb .
# бинарь: ~/wine110/opt/opt/wine-devel/bin/wine
```

ВНИМАНИЕ: `Filename:` в Packages-индексе winehq указан относительно
`dists/<suite>/` — не подставляйте `binary-amd64/` в путь (получите
NoSuchKey). Кодирование `~` в URL — `%7E`.

Дальше — отдельный префикс под wine 11 (старый `~/.showtime-wine`
оставляем для wine 9):

```bash
export WINEPREFIX=~/wine110-prefix
export WINE=~/wine110/opt/opt/wine-devel/bin/wine
mkdir -p $WINEPREFIX && $WINE wineboot --init
```

Грабли нового «wow64»-режима wine 11 (префикс без 32-бит половины):
`wineboot` создаёт `system32`, но НЕ `syswow64`, а запуск любого PE
ищет `syswow64\ntdll.dll` → `c0000135`. Обход:

```bash
mkdir -p $WINEPREFIX/drive_c/windows/syswow64
cp $WINEPREFIX/drive_c/windows/system32/ntdll.dll \
   $WINEPREFIX/drive_c/windows/syswow64/ntdll.dll
```

Python 3.13 ставится **не MSI-инсталлятором** (он 32-битный PE и в
new-wow64-режиме не стартует: `ShellExecuteEx failed`), а **embeddable
zip**:

```bash
curl -sSL -o /tmp/py313embed.zip \
  "https://www.python.org/ftp/python/3.13.7/python-3.13.7-embed-amd64.zip"
unzip /tmp/py313embed.zip -d $WINEPREFIX/drive_c/Python313
# включить site-packages: раскомментировать 'import site' в python313._pth
sed -i 's/#import site/import site/' \
  $WINEPREFIX/drive_c/Python313/python313._pth
# pip:
curl -sSL -o $WINEPREFIX/drive_c/Python313/get-pip.py \
  https://bootstrap.pypa.io/get-pip.py
$WINE Z:\\...\\Python313\\python.exe get-pip.py
```

Зависимости: `pipenv requirements` (выбросить Linux-only пакеты —
`jeepney` и т.п. — иначе pip упадёт) → `python -m pip install -r`.

Проверка префикса перед сборкой:

```bash
$WINE Z:\\...\\Python313\\python.exe -c "import aubio; print('ok')"
```

После этого сборка:

```bash
export SHOWTIME_WINE_PREFIX=~/wine110-prefix
export PATH="$HOME/wine110/opt/opt/wine-devel/bin:$PATH"   # wine 11 первым в PATH
pipenv run python scripts/build.py --target windows
```

`build.py` выбирает wine через `shutil.which("wine")` — PATH решает,
какой wine будет использован.

### Переменные окружения wine-сборки

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `SHOWTIME_WINE_PREFIX` | `~/.showtime-wine` | путь wine-префикса |
| `SHOWTIME_WINE_PYTHON_VERSION` | `3.13.7` | версия python для windows |
| `SHOWTIME_WINE_BUILD_DIR` | `~/.showtime-wine-build` | каталог лога pyinstaller и вспомогательного скрипта сборки |

### Известные особенности wine (грабли)

Эти проблемы обнаружены и обойдены на wine 9.0 (Ubuntu) и wine 11.17
(winehq .deb без sudo). Если собираете на другом wine — поведение может
отличаться.

1. **`init_sys_streams: Invalid handle` при запуске pyinstaller.**
   Если pyinstaller.exe запущен напрямую из linux-шелла (особенно с
   пайпом/редиректом), embedded python падает при инициализации
   стандартных потоков. Обход в `build.py`: pyinstaller запускается как
   subprocess самого wine-python, а его stdout/stderr перенаправляются в
   файл средствами wine-python:
   `~/.showtime-wine-build/pyinstaller.log`.
2. **`ensurepip` падает** (`CopyFile2`) — pip ставится распаковкой wheel.
3. **Python 3.14 installer падает** — используется 3.13.
4. **Qt6Core.dll не грузится без ICU DLL** — см. шаг 6 setup-wine.sh.
5. **Запуск собранного .exe из терминала** — те же грабли со stdout:
   если нужен вывод exe под wine, перенаправляйте его в файл
   (средствами wine-python subprocess), а не shell-пайпом. В реальном
   windows-консольном запуске проблемы нет.
6. **Код должен работать на python 3.13.** Аннотации с
   `TYPE_CHECKING`-импортами обязаны быть строковыми
   (`host: "Host"`, не `host: Host`) — на 3.14 аннотации ленивые
   (PEP 649) и нестроковая аннотация проходит, а на 3.13 даёт
   `NameError` в рантайме собранного exe.
7. **`unimplemented function ucrtbase.dll.crealf`** (wine 9, при
   импорте нативных C-расширений — aubio и т.п.): builtin ucrtbase
   wine 9 — заглушки для части CRT. Решение — wine ≥ 11 (см. вариант
   2а выше). Форсировать native ucrtbase через
   `WINEDLLOVERRIDES=ucrtbase=n` **нельзя** — builtin-библиотеки wine
   (sechost, ws2_32) требуют builtin ucrtbase и всё ломается.
8. **`ShellExecuteEx failed: General failure` при запуске
   `Scripts\pyinstaller.exe` (или иного pip-script)** — это zip-shim
   (exe-обёртка pip-скрипта), `ShellExecuteEx` под wine не находит
   ассоциацию. Решение: вызывать `python.exe -m PyInstaller` (см.
   `build.py`), не через `Scripts\*.exe`. Также касается pip,
   других pip-скриптов.
9. **Wine 11 new-wow64: `syswow64\ntdll.dll` не найден (c0000135)** —
   `wineboot --init` создаёт префикс только с `system32`. Обход:
   скопировать `ntdll.dll` из `system32` в созданный вручную
   `syswow64/` (см. вариант 2а).
10. **MSI-инсталляторы (python, иные) не стартуют в new-wow64 wine 11**
    (`ShellExecuteEx failed`) — инсталлятор 32-битный. Обход: для
    python — embeddable zip + get-pip (см. вариант 2а); для прочих —
    искать zip-поставку или ставить инсталлятором под wine 9.
11. **Ассоциация «какой wine будет использован»** — `build.py` берёт
    wine через `shutil.which("wine")`: первым в PATH. Для wine 11
    ставьте `$HOME/wine110/opt/opt/wine-devel/bin` первым в PATH и
    `SHOWTIME_WINE_PREFIX` на соответствующий префикс. Смешивать
    префикс одного wine с бинарём другого — источник
    `init_sys_streams` и прочих загадочных падений.

## smoke-тесты сборки

Быстрые проверки логики `build.py` входят в обычный прогон:

```bash
pipenv run pytest tests/test_build.py -m "not build"
```

Smoke-тесты артефактов помечены `build` и запускаются явно:

```bash
pipenv run python scripts/build.py                 # собрать артефакт
pipenv run pytest tests/test_build.py -m build
```

Покрывают:
- `--help` артефакта отрабатывает с нулевым кодом;
- битый конфиг → ненулевой код выхода + сообщение об ошибке валидации
  (`components.type: Must be one of ...`).

Тесты сами находят свежий `dist/showtime-*.x64.(bin|exe)`; без артефакта
— пропускаются. Windows-артефакт проверяется только на windows-хосте;
на linux его можно проверить вручную через wine:

```bash
# вывод exe под wine — в файл, не пайпом (см. «грабли», п.5)
WINEPREFIX=~/.showtime-wine wine dist/showtime-<версия>.windows.x64.exe \
    --config path/to/config.json
```

(При запуске из терминала с пайпом возможен `Invalid handle`; в
реальной windows-консоли этого нет.)

## Устранение неполадок

| Симптом | Причина | Решение |
|---|---|---|
| `wine: Unimplemented function KERNEL32.dll.CopyFile2` | wine 9 не реализует CopyFile2 | использовать python 3.13 (`SHOWTIME_WINE_PYTHON_VERSION`), pip через wheel |
| `Fatal Python error: init_sys_streams: Invalid handle` | pyinstaller/exe запущен через shell-пайп | собирать через `build.py` (он уже обходит), вывод exe — в файл |
| `DLL load failed while importing QtCore` | нет ICU DLL | `./scripts/setup-wine.sh` (шаг ICU) |
| exe сразу падает с `NameError: name 'Host' is not defined` | нестроковая аннотация при TYPE_CHECKING | сделать аннотацию строковой (`"Host"`) |
| `Build complete!`, но артефакта нет | сборка не в том каталоге | проверить, что запуск из корня проекта; `dist/` создаётся PyInstaller'ом |
| `unimplemented function ucrtbase.dll.crealf` (при сборке/импорте aubio) | wine 9 builtin ucrtbase — заглушки CRT | wine ≥ 11 (вариант 2а); не форсировать native ucrtbase |
| `ShellExecuteEx failed: General failure` на `Scripts\*.exe` | zip-shim pip-скрипта, нет ассоциации | вызывать `python.exe -m <Module>` (`build.py` уже так делает) |
| `failed to load ...syswow64\ntdll.dll` (wine 11, новый префикс) | new-wow64: wineboot не создаёт syswow64 | скопировать `ntdll.dll` из `system32` в `syswow64` (вариант 2а) |
| MSI-инсталлятор не стартует (wine 11, new-wow64) | инсталлятор 32-битный | python — embeddable zip + get-pip; прочее — ставить под wine 9 |
| aubio-импорт падает только в собранном exe | проверьте, что aubio-натива попала в PKG | разбор CArchive: тип `b`-записи `aubio\_aubio*.pyd` + `aubio_ledfx.libs\*.dll` |

## Релиз

Конвенция имён артефактов (см. [release process](../release-propcess/index.md)):

- `showtime-<tag>.windows.x64.exe`
- `showtime-<tag>.linux.x64.bin`

`build.py` именует артефакт по `git describe`; чтобы имя совпало с тегом
релиза, собирайте на теге (или с `--no-rename` и переименуйте вручную).

* [English](index-en.md)
