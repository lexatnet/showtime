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
| `scripts/build-for-linux.sh` | Обёртка над `scripts/build.py` (linux, нативно; аргументы прокидываются) |
| `scripts/build-for-windows.bat` | Обёртка над `scripts/build.py` (windows, нативно) |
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
   Та же версия зашивается в артефакт (`src/app/_build_version.py`,
   в `.gitignore`) и печатается бинарником по `--version`:
   `dist/showtime --version` → `Showtime 0.0.1-alpha-39-g8bfcb2c`.
4. Рядом остаются служебные `dist/showtime(.exe)` (без версии) — это
   выход PyInstaller, из которого делается копия.

Зависимости для PyInstaller берутся из окружения, в котором он запущен:
на linux — из pipenv-venv (`pipenv install --dev`), в wine — из
wine-python (см. `scripts/setup-wine.sh`).

Всё, что импортируется в рантайме, обязано быть в `[packages]` Pipfile, а
не только в `[dev-packages]`: linux-сборка идёт из venv с dev-пакетами и
«забытую» рантайм-зависимость прячет, а windows-сборка ставит только
`[packages]` — в артефакте модуля не окажется, импорт упадёт
`ModuleNotFoundError` (импорт `component_form` из-за отсутствующего
`pygments` молча ломал форму редактирования компонента). За этим следит
`tests/test_runtime_dependencies.py`.

## Быстрая сборка

```bash
pipenv install --dev          # один раз
pipenv run python scripts/build.py                # для текущей ОС
pipenv run python scripts/build.py --target linux
pipenv run python scripts/build.py --target windows
```

Флаг `--no-rename` — собрать без версионированной копии (оставить
только `dist/showtime(.exe)`).

Флаг `--expect-version <tag>` — сборка релиза: если `git describe` не равен
тегу (HEAD ушёл вперёд), сборка падает до PyInstaller, а не выпускает
артефакт с версией `<тег>-N-g<хеш>`.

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

Всё окружение настраивается одним скриптом:

```bash
./scripts/setup-wine.sh
```

Скрипт идемпотентен (повторный запуск пропускает готовые шаги) и по
умолчанию (`SHOWTIME_WINE_VERSION=11`) ставит **wine 11 без sudo** —
его builtin ucrtbase реализует CRT-математику, которой нет в wine 9
(см. «грабли», п.7), поэтому aubio и другие C-расширения собираются
только на wine ≥ 11:

1. Скачивает winehq `.deb` (без sudo) и распаковывает `dpkg -x` в
   `~/wine110`; бинарь `~/wine110/opt/opt/wine-devel/bin/wine` ставится
   первым в PATH — wineboot/wine/wineserver/winepath используются от
   него. Версия проверяется (защита от смешивания wine и префикса
   разных версий, «грабли», п.11).
2. Создаёт отдельный wine-префикс `~/wine110-prefix` (системный
   `~/.wine` не трогается) и делает фикс new-wow64: копирует
   `ntdll.dll` из `system32` в `syswow64` («грабли», п.9).
3. Устанавливает python 3.13.7 **embeddable zip'ом** в
   `C:\Python313` — MSI-инсталлятор в new-wow64 wine 11 не стартует
   («грабли», п.10); включает `import site` в `python313._pth`.
   Python 3.14 не используется — на wine не собирается.
4. Ставит pip через `get-pip.py`.
5. Ставит pyinstaller (`python -m pip install`; `Scripts\*.exe` —
   zip-shim, ShellExecuteEx под wine их не запускает — «грабли», п.8)
   и зависимости проекта (requirements генерируются из Pipfile через
   `pipenv requirements`).
6. ICU DLL (`icuuc.dll`, `icuin.dll`, `icu.dll`) не нужны: wine 11
   содержит их сам (на wine 9 скрипт ставит их из релиза
   [FaithLife-Community/icu](https://github.com/FaithLife-Community/icu/releases)).

После настройки собрать достаточно одной командой:

```bash
pipenv run python scripts/build.py --target windows
```

`build.py` сам берёт wine 11 из `SHOWTIME_WINE110_DIR` (`~/wine110`) и
префикс `~/wine110-prefix`; системный wine из PATH используется, только
если его мажорная версия не ниже 11 (иначе — ошибка с подсказкой про
`ucrtbase.crealf`). `SHOWTIME_WINE_PREFIX` переопределяет префикс,
`SHOWTIME_WINE_VERSION=9` возвращает прежний путь на системном wine.

Для системного wine 9 (старый путь, без aubio): `sudo apt install wine`,
затем `SHOWTIME_WINE_VERSION=9 ./scripts/setup-wine.sh` — префикс
`~/.showtime-wine`, python ставится MSI-инсталлятором, pip —
распаковкой wheel (`ensurepip` падает: `KERNEL32.CopyFile2` не
реализован), ICU DLL ставятся отдельно.

Проверить префикс отдельно:

```bash
./scripts/setup-wine.sh   # повторный запуск выведет статус каждого шага
```

### Переменные окружения wine-сборки

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `SHOWTIME_WINE_VERSION` | `11` | версия wine: `11` (winehq .deb без sudo) или `9` (системный) |
| `SHOWTIME_WINE_PREFIX` | `11`: `~/wine110-prefix`, `9`: `~/.showtime-wine` | путь wine-префикса |
| `SHOWTIME_WINE_PYTHON_VERSION` | `3.13.7` | версия python для windows |
| `SHOWTIME_WINE110_DIR` | `~/wine110` | каталог распакованного wine 11 |
| `SHOWTIME_WINE_WINEHQ_VERSION` | `11.17~noble-1` | версия пакета winehq (`~` в URL кодируется как `%7E`) |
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
   wine 9 — заглушки для части CRT. Решение — wine ≥ 11 (скрипт
   setup-wine.sh ставит его по умолчанию). Форсировать native ucrtbase через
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
   `syswow64/` (см. скрипт setup-wine.sh (wine 11)).
10. **MSI-инсталляторы (python, иные) не стартуют в new-wow64 wine 11**
    (`ShellExecuteEx failed`) — инсталлятор 32-битный. Обход: для
    python — embeddable zip + get-pip (см. скрипт setup-wine.sh (wine 11)); для прочих —
    искать zip-поставку или ставить инсталлятором под wine 9.
11. **Ассоциация «какой wine будет использован»** — `build.py` при
    `SHOWTIME_WINE_VERSION=11` (по умолчанию) берёт wine 11 напрямую из
    `SHOWTIME_WINE110_DIR` (`~/wine110`) и префикс `~/wine110-prefix`,
    PATH не нужен; системный wine из PATH подключается, только если он
    не старше 11. Смешивать префикс одного wine с бинарём другого —
    источник `init_sys_streams` и прочих загадочных падений.
12. **Данные, читаемые кодом по пути от `__file__`** (например
    `app/ui/tokens.py` читает `docs/dev/design/tokens.json`): в onefile
    exe таких путей нет — код обязан резолвить их через
    `sys._MEIPASS` (кандидатом, не падением: см. `tokens.py`,
    `i18n.py`, `theme.py`), а `build.py` — класть файл в бандл через
    `--add-data ...;docs/dev/design`. Каждый такой файл добавляйте в
    ОБЕ ветки `pyinstaller_command` (linux и wine).
13. **Модули, импортируемые лениво или динамическим importlib, не
    попадают в бандл автоматически.** PyInstaller видит только верхние
    импорты точки входа. `soundcard` (захват WASAPI loopback в
    audio_stream) импортируется внутри функции, а его бэкенд
    (`mediafoundation`/`pulseaudio`) — importlib'ом: без явных
    `--hidden-import soundcard soundcard.mediafoundation
    soundcard.pulseaudio aubio` exe падает `ModuleNotFoundError` при
    выбора реального источника. hiddenimports добавляйте в ОБЕ ветки
    `pyinstaller_command` И в шаблон `build-win.py`.
14. **Зависимости wine-префикса ставятся один раз при настройке.**
    setup-wine.sh ставит в `C:\\Python313` то, что было в Pipfile на
    момент настройки; новая зависимость из Pipfile в существующий
    префикс НЕ попадает — hiddenimport даёт
    `ERROR: Hidden import '...' not found` (некритично, но модуля в
    бандле не будет). Обход: доустановить руками
    `WINEPREFIX=~/wine110-prefix wine C:\\Python313\\python.exe -m pip
    install <pkg>` и пересобрать; свежий префикс получит её сам.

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
WINEPREFIX=~/wine110-prefix ~/wine110/opt/opt/wine-devel/bin/wine \
    dist/showtime-<версия>.windows.x64.exe --config path/to/config.json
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
| `unimplemented function ucrtbase.dll.crealf` (при сборке/импорте aubio) | wine 9 builtin ucrtbase — заглушки CRT | wine ≥ 11 (скрипт setup-wine.sh (wine 11)); не форсировать native ucrtbase |
| `ShellExecuteEx failed: General failure` на `Scripts\*.exe` | zip-shim pip-скрипта, нет ассоциации | вызывать `python.exe -m <Module>` (`build.py` уже так делает) |
| `failed to load ...syswow64\ntdll.dll` (wine 11, новый префикс) | new-wow64: wineboot не создаёт syswow64 | скопировать `ntdll.dll` из `system32` в `syswow64` (скрипт setup-wine.sh (wine 11)) |
| MSI-инсталлятор не стартует (wine 11, new-wow64) | инсталлятор 32-битный | python — embeddable zip + get-pip; прочее — ставить под wine 9 |
| aubio-импорт падает только в собранном exe | проверьте, что aubio-натива попала в PKG | разбор CArchive: тип `b`-записи `aubio\_aubio*.pyd` + `aubio_ledfx.libs\*.dll` |
| `ModuleNotFoundError: No module named 'app.lib.component.<type>'` на старте собранного файла | классы компонентов резолвятся строками из реестра, статических импортов pyinstaller не видит | в команде сборки нужны `--collect-submodules app.lib.component` и `--paths src`; сам пакет `app` виден сборке только с `PYTHONPATH=src` (`build.py` ставит всё сам) |

## Релиз

Конвенция имён артефактов (см. [release process](../release-process/index.md)):

- `showtime-<version>.windows.x64.exe`
- `showtime-<version>.linux.x64.bin`

`<version>` — тег без ведущего «v» (`v0.0.6-alpha` → `0.0.6-alpha`).

`build.py` именует артефакт по `git describe`; чтобы имя совпало с тегом
релиза, собирайте на теге (или с `--no-rename` и переименуйте вручную).

* [English](index-en.md)
