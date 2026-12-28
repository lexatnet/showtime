"""Единый скрипт сборки showtime в один исполняемый файл (PyInstaller).

Целевые платформы:
- linux  -- сборка на/для linux (нативно)
- windows -- сборка для windows:
    * на windows: нативно (pipenv run python scripts/build.py --target windows)
    * на linux: через wine, если он установлен; иначе ошибка с подсказкой

Артефакт кладётся в dist/ с именем по конвенции релизов:
    showtime-<version>.linux.x64.bin
    showtime-<version>.windows.x64.exe
где <version> берётся из git tag (v*) или, без тега, из имени ветки/коммита.

Запуск:
    pipenv run python scripts/build.py                # для текущей ОС
    pipenv run python scripts/build.py --target windows
    pipenv run python scripts/build.py --no-rename    # оставить dist/showtime(.exe)
    pipenv run python scripts/build.py --expect-version v0.0.4-alpha  # сборка релиза

Кросс-сборка под windows использует wine-префикс из SHOWTIME_WINE_PREFIX
(по умолчанию ~/.showtime-wine — настраивается scripts/setup-wine.sh).
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = PROJECT_DIR / "dist"
BUILD_DIR = PROJECT_DIR / "build"
SRC_DIR = PROJECT_DIR / "src"

# Зашиваемая в артефакт версия: читается app/lib/version.py (файл в .gitignore).
BUILD_VERSION_FILE = SRC_DIR / "app" / "_build_version.py"

ARTIFACT_NAMES = {
    ("linux", "linux"): "showtime.linux.x64.bin",
    ("windows", "windows"): "showtime.windows.x64.exe",
    ("windows", "linux"): "showtime.windows.x64.exe",  # cross-сборка через wine
}

WINE = shutil.which("wine")
WINE_PREFIX = os.environ.get("SHOWTIME_WINE_PREFIX", str(Path.home() / ".showtime-wine"))
WINE_PYTHON = r"C:\Python313\python.exe"


def _compile_translations() -> None:
    """Собрать locale/*/LC_MESSAGES/*.mo из .po (если есть что собирать).

    Переводы попадают в артефакт через --add-data locale; .mo в git
    не хранятся. Отсутствие каталога/ошибка компиляции не роняет сборку
    только если каталога нет вовсе; битый .po — ошибка (SystemExit).
    """
    locale_dir = PROJECT_DIR / "locale"
    if not locale_dir.exists():
        return
    script = PROJECT_DIR / "scripts" / "build-translations.py"
    subprocess.run(
        [sys.executable, str(script), "--root", str(locale_dir)],
        cwd=PROJECT_DIR,
        check=True,
    )


def current_os() -> str:
    """ОС хоста: 'linux' | 'windows'."""
    system = platform.system().lower()
    if system == "windows":
        return "windows"
    if system == "linux":
        return "linux"
    raise SystemExit(f"Unsupported host OS: {system}")


def git_describe_version() -> str:
    """Версия из последнего git-тега (v*), иначе dev-суффикс."""
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--match=v*", "--abbrev=7"],
            cwd=PROJECT_DIR,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip().lstrip("v")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "dev"


def version_matches(actual: str, expected: str) -> bool:
    """Совпадает ли собираемая версия с ожидаемой (тегом релиза), без 'v'."""
    return actual.strip().lstrip("v") == expected.strip().lstrip("v")


def ensure_expected_version(actual: str, expected: str | None) -> None:
    """Прервать сборку, если версия не та, что ожидали (тег релиза).

    Ожидание совпадает с тегом: собирать нужно коммит самого тега, иначе
    в артефакт попадёт ``<тег>-N-g<хеш>`` и имя файла разойдётся с релизом.
    """
    if expected is None or version_matches(actual, expected):
        return
    raise SystemExit(
        f"[build] ERROR: собираемая версия {actual!r} не совпадает с ожидаемой "
        f"{expected!r}: HEAD не на этом теге (в имени артефакта и в --version "
        f"окажется другое значение)"
    )


def write_build_version(version: str) -> None:
    """Зашить версию в артефакт: ``app/_build_version.py`` для ``--version``.

    В собранном onefile-бинарнике нет ни git, ни тегов — версия берётся
    из этого модуля (см. ``app/lib/version.py``). Файл в ``.gitignore``.
    """
    BUILD_VERSION_FILE.write_text(
        '"""Версия сборки (генерируется scripts/build.py; файл в .gitignore)."""\n'
        "\n"
        f'VERSION = "{version}"\n',
        encoding="utf-8",
    )


def pyinstaller_command(target: str) -> list[str]:
    """Команда pyinstaller для целевой платформы.

    На linux для windows используется wine: ожидается, что внутри wine-префикса
    установлен python + pyinstaller (см. docs/dev/build).
    """
    if target == current_os():
        return [
            sys.executable,
            "-m",
            "PyInstaller",
            "--onefile",
            "--name",
            "showtime",
            # спека и рабочие файлы — в build/, не в корне репозитория
            "--distpath",
            "dist",
            "--workpath",
            str(BUILD_DIR / "pyi-work"),
            "--specpath",
            str(BUILD_DIR / "pyi-work"),
            # тема: QSS генерируется scripts/gen_qss.py из tokens.json
            "--add-data",
            f"{SRC_DIR / 'app' / 'ui' / 'showtime.qss'}{os.pathsep}app/ui",
            "--add-data",
            f"{SRC_DIR / 'app' / 'ui' / 'showtime-light.qss'}{os.pathsep}app/ui",
            # звук: soundcard импортируется лениво (WasapiLoopbackSource) и
            # бэкенд — динамическим importlib, aubio — C-расширение
            "--hidden-import",
            "soundcard",
            "--hidden-import",
            "soundcard.mediafoundation",
            "--hidden-import",
            "soundcard.pulseaudio",
            "--hidden-import",
            "aubio",
            # дизайн-токены: app/ui/tokens.py в рантайме читает tokens.json
            "--add-data",
            f"{PROJECT_DIR / 'docs' / 'dev' / 'design' / 'tokens.json'}"
            f"{os.pathsep}docs/dev/design",
            # переводы UI (locale/ru/LC_MESSAGES/showtime.mo), если собраны
            *(
                (
                    "--add-data",
                    f"{PROJECT_DIR / 'locale'}{os.pathsep}locale",
                )
                if (PROJECT_DIR / "locale").exists()
                else []
            ),
            "src/main.py",
        ]
    if target == "windows" and current_os() == "linux":
        if WINE is None:
            raise SystemExit(
                "Cross-сборка под windows требует wine.\n"
                "Установите wine и настройте префикс: ./scripts/setup-wine.sh\n"
                "(см. docs/dev/build/index.md) либо собирайте на windows-машине."
            )
        return [
            WINE,
            "pyinstaller",
            "--onefile",
            "--name",
            "showtime.exe",
            "--add-data",
            "app\\ui\\showtime.qss;app/ui",
            "--add-data",
            "app\\ui\\showtime-light.qss;app/ui",
            "--add-data",
            "docs\\dev\\design\\tokens.json;docs/dev/design",
            "--add-data",
            "locale;locale",
            "src\\main.py",
        ]
    raise SystemExit(f"Cannot build for {target!r} on {current_os()!r}")


def build(target: str, expected_version: str | None = None) -> Path:
    """Собирает проект и возвращает путь к версионированному артефакту.

    Args:
        target: целевая платформа ('linux' | 'windows').
        expected_version: ожидаемая версия (тег релиза); несовпадение —
            ошибка до запуска PyInstaller.
    """
    # версия проверяется до любой работы: не та версия — выходим сразу
    version = git_describe_version()
    ensure_expected_version(version, expected_version)
    print(f"[build] version: {version}")
    _compile_translations()
    # версия зашивается в артефакт до PyInstaller (её печатает --version)
    write_build_version(version)
    command = pyinstaller_command(target)
    print(f"[build] {target}:", " ".join(command))

    env = os.environ.copy()
    if target == "windows" and current_os() == "linux":
        # wine-префикс с python+pyinstaller (настраивается scripts/setup-wine.sh)
        env.setdefault("WINEPREFIX", WINE_PREFIX)
        _build_windows_via_wine(env)
        built = DIST_DIR / "showtime.exe"
    else:
        subprocess.run(command, cwd=PROJECT_DIR, check=True, env=env)
        built = DIST_DIR / "showtime"

    if not built.exists():
        raise SystemExit(f"[build] pyinstaller finished, but {built} not found")

    extension = ".exe" if target == "windows" else ".bin"
    artifact = DIST_DIR / f"showtime-{version}.{target}.x64{extension}"
    shutil.copy2(built, artifact)
    print(f"[build] artifact: {artifact}")
    return artifact


def _build_windows_via_wine(env: dict[str, str]) -> None:
    """Кросс-сборка под windows через wine.

    PyInstaller под wine падает с 'init_sys_streams: Invalid handle', если
    запущен через shell-пайп/редирект linux-шелла. Обход: запуск pyinstaller
    как subprocess самого wine-python c stdout/stderr, перенаправленными в
    файл средствами wine (см. scripts/setup-wine.sh, docs/dev/build).
    """
    work_dir = Path(
        os.environ.get("SHOWTIME_WINE_BUILD_DIR", str(Path.home() / ".showtime-wine-build"))
    )
    work_dir.mkdir(parents=True, exist_ok=True)
    log_path = work_dir / "pyinstaller.log"
    build_script = work_dir / "build-win.py"

    project_w = "Z:" + str(PROJECT_DIR).replace("/", "\\")
    # QSS-темы (dark/light) и новые зависимости (numpy, aubio) кладутся
    # pyinstaller'ом автоматически: импорты в src/main.py и config_editor
    # дают hiddenimports; данные — через dist-путь (add-data шаблон windows).
    # Запуск через python -m PyInstaller, а не Scripts\pyinstaller.exe:
    # последний — zip-shim, ShellExecuteEx под wine не может его запустить
    # (нет файловой ассоциации для exe-скриптов pip).
    # переводы UI (locale/<lang>/LC_MESSAGES/showtime.mo), если собраны
    locale_line = (
        f"     '--add-data', r'{project_w}\\locale;locale',\n"
        if (PROJECT_DIR / "locale").exists()
        else ""
    )
    build_script.write_text(
        "import subprocess\n"
        "log = open(r'Z:" + str(log_path).replace("/", "\\") + "', 'w')\n"
        "p = subprocess.run(\n"
        f"    [r'C:\\Python313\\python.exe', '-m', 'PyInstaller',\n"
        f"     '--onefile', '--name', 'showtime.exe',\n"
        f"     '--add-data', r'{project_w}\\src\\app\\ui\\showtime.qss;app/ui',\n"
        f"     '--add-data', r'{project_w}\\src\\app\\ui\\showtime-light.qss;app/ui',\n"
        # звук: soundcard импортируется лениво, бэкенд — динамическим
        # importlib; aubio — C-расширение (как у linux-ветки выше)
        "     '--hidden-import', 'soundcard',\n"
        "     '--hidden-import', 'soundcard.mediafoundation',\n"
        "     '--hidden-import', 'soundcard.pulseaudio',\n"
        "     '--hidden-import', 'aubio',\n"
        # дизайн-токены: app/ui/tokens.py в рантайме читает через sys._MEIPASS
        f"     '--add-data', r'{project_w}\\docs\\dev\\design\\tokens.json;docs/dev/design',\n"
        f"{locale_line}"
        f"     '--distpath', r'{project_w}\\dist',\n"
        f"     '--workpath', r'C:pyi-work',\n"
        f"     '--specpath', r'C:pyi-work',\n"
        f"     r'{project_w}\\src\\main.py'],\n"
        "    cwd=r'" + project_w + "',\n"
        "    stdout=log, stderr=subprocess.STDOUT,\n"
        ")\n"
        "raise SystemExit(p.returncode)\n",
        encoding="utf-8",
    )

    wine_env = {k: v for k, v in env.items() if k in ("WINEPREFIX", "WINEDEBUG", "PATH", "HOME")}
    wine_env.setdefault("WINEDEBUG", "-all")
    result = subprocess.run(
        [WINE, WINE_PYTHON, "Z:" + str(build_script).replace("/", "\\")],
        cwd=PROJECT_DIR,
        env=wine_env,
        check=False,
    )
    if result.returncode != 0:
        print(f"[build] pyinstaller log: {log_path}")
        raise SystemExit(f"[build] wine pyinstaller failed with exit code {result.returncode}")


def main() -> None:
    """CLI: собирает для --target (по умолчанию — текущая ОС)."""
    parser = argparse.ArgumentParser(description="Build showtime executable")
    parser.add_argument(
        "--target",
        choices=["linux", "windows"],
        default=current_os(),
        help="target platform (default: current OS)",
    )
    parser.add_argument(
        "--no-rename",
        action="store_true",
        help="skip versioned copy; keep dist/showtime(.exe) only",
    )
    parser.add_argument(
        "--expect-version",
        default=None,
        metavar="TAG",
        help="fail if the built version differs from this release tag",
    )
    args = parser.parse_args()

    if args.no_rename:
        version = git_describe_version()
        ensure_expected_version(version, args.expect_version)
        print(f"[build] version: {version}")
        write_build_version(version)
        command = pyinstaller_command(args.target)
        print(f"[build] {args.target}:", " ".join(command))
        subprocess.run(command, cwd=PROJECT_DIR, check=True)
        return

    build(args.target, expected_version=args.expect_version)


if __name__ == "__main__":
    main()
