"""Тесты сборки исполняемого файла (PyInstaller).

Быстрые юнит-тесты проверяют логику scripts/build.py без запуска сборки.

Смоук-тесты сборки помечены `build` и по умолчанию ВЫКЛЮЧЕНЫ — запускаются
явно (каждая сборка занимает минуты):

    pipenv run pytest -m build -m '' -k '' tests/test_build.py -m build

или проще:

    pipenv run pytest tests/test_build.py -m build

Смоук-тесты пропускаются, если артефакт ещё не собран:
    pipenv run python scripts/build.py            # соберёт под текущую ОС
    pipenv run pytest tests/test_build.py -m build
"""

import json
import os
import platform
import signal
import subprocess
from pathlib import Path

import pytest

from scripts.build import (
    ARTIFACT_NAMES,
    current_os,
    git_describe_version,
    pyinstaller_command,
    wine_binary,
    wine_major,
    wine_prefix,
)

pytestmark = [
    pytest.mark.build,
    pytest.mark.skipif(
        os.environ.get("SKIP_BUILD_TESTS") == "1",
        reason="SKIP_BUILD_TESTS=1",
    ),
]

PROJECT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = PROJECT_DIR / "dist"


# ---------------------------------------------------------------------------
# Юнит-тесты логики скрипта (быстрые, без сборки)
# ---------------------------------------------------------------------------


def test_current_os_matches_platform():
    expected = {"Linux": "linux", "Windows": "windows"}[platform.system()]
    assert current_os() == expected


def test_pyinstaller_command_for_current_os():
    command = pyinstaller_command(current_os())
    assert "--onefile" in command
    assert "src/main.py" in command
    assert "--name" in command
    # нативная сборка не должна требовать wine
    assert "wine" not in " ".join(command)


def test_pyinstaller_command_collects_component_submodules():
    """Реестр резолвит классы компонентов по строкам — нужен collect-submodules.

    Без него pyinstaller не кладёт пакеты компонентов в артефакт, и любой
    конфиг падает на старте с ModuleNotFoundError: app.lib.component.<type>.
    """
    command = pyinstaller_command(current_os())
    index = command.index("--collect-submodules")
    assert command[index + 1] == "app.lib.component"


def test_artifact_names_cover_supported_combinations():
    assert ARTIFACT_NAMES[("linux", "linux")] == "showtime.linux.x64.bin"
    assert ARTIFACT_NAMES[("windows", "windows")] == "showtime.windows.x64.exe"
    assert ARTIFACT_NAMES[("windows", "linux")] == "showtime.windows.x64.exe"


def test_unsupported_target_raises(monkeypatch):
    # windows-цель на windows-хосте не поддерживается нативно (нет такой комбинации)
    monkeypatch.setattr("scripts.build.current_os", lambda: "windows")
    with pytest.raises(SystemExit, match="Cannot build"):
        pyinstaller_command("linux")


def test_git_describe_version_returns_string():
    version = git_describe_version()
    assert isinstance(version, str)
    assert len(version) > 0


def test_script_is_invocable():
    result = subprocess.run(
        ["python", "scripts/build.py", "--help"],
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "--target" in result.stdout


# ---------------------------------------------------------------------------
# Выбор wine для кросс-сборки (без запуска wine и сборки)
# ---------------------------------------------------------------------------


def test_wine_major_parses_version_line():
    assert wine_major("wine-11.17") == 11
    assert wine_major("wine-10.0 (Ubuntu 10.0~repack-12ubuntu1)") == 10
    assert wine_major("wine-9.0-rc1") == 9
    assert wine_major("") == 0
    assert wine_major("garbage") == 0


def test_wine_binary_prefers_wine11_from_setup(monkeypatch, tmp_path):
    """wine 11 из каталога setup-wine.sh побеждает системный, без опроса версии."""
    wine11 = tmp_path / "wine"
    wine11.write_text("#!/bin/sh\n", encoding="utf-8")
    wine11.chmod(0o755)
    monkeypatch.setattr("scripts.build.WINE110_BIN_DIR", tmp_path)
    monkeypatch.setattr("scripts.build.WINE_VERSION", "11")
    monkeypatch.setattr("scripts.build.wine_version", lambda binary: "wine-10.0")

    assert wine_binary() == str(wine11)


def test_wine_binary_falls_back_to_recent_system_wine(monkeypatch, tmp_path):
    monkeypatch.setattr("scripts.build.WINE110_BIN_DIR", tmp_path / "missing")
    monkeypatch.setattr("scripts.build.WINE_VERSION", "11")
    monkeypatch.setattr("scripts.build.shutil.which", lambda name: "/usr/bin/wine")
    monkeypatch.setattr("scripts.build.wine_version", lambda binary: "wine-11.17")

    assert wine_binary() == "/usr/bin/wine"


def test_wine_binary_rejects_old_system_wine(monkeypatch, tmp_path):
    """wine 10 валит кросс-сборку на ucrtbase.crealf — ошибка с подсказкой."""
    monkeypatch.setattr("scripts.build.WINE110_BIN_DIR", tmp_path / "missing")
    monkeypatch.setattr("scripts.build.WINE_VERSION", "11")
    monkeypatch.setattr("scripts.build.shutil.which", lambda name: "/usr/bin/wine")
    monkeypatch.setattr("scripts.build.wine_version", lambda binary: "wine-10.0")

    with pytest.raises(SystemExit, match="ucrtbase.crealf"):
        wine_binary()


def test_wine_binary_honours_wine9_mode(monkeypatch, tmp_path):
    """SHOWTIME_WINE_VERSION=9 — прежнее поведение: системный wine без проверки."""
    calls: list[str] = []
    monkeypatch.setattr("scripts.build.WINE110_BIN_DIR", tmp_path / "missing")
    monkeypatch.setattr("scripts.build.WINE_VERSION", "9")
    monkeypatch.setattr("scripts.build.shutil.which", lambda name: "/usr/bin/wine")
    monkeypatch.setattr(
        "scripts.build.wine_version", lambda binary: calls.append(binary) or "wine-9.0"
    )

    assert wine_binary() == "/usr/bin/wine"
    assert calls == []


def test_wine_prefix_follows_wine_version(monkeypatch):
    monkeypatch.delenv("SHOWTIME_WINE_PREFIX", raising=False)
    monkeypatch.setattr("scripts.build.WINE_VERSION", "11")
    assert wine_prefix().endswith("wine110-prefix")
    monkeypatch.setattr("scripts.build.WINE_VERSION", "9")
    assert wine_prefix().endswith(".showtime-wine")


def test_wine_prefix_env_override(monkeypatch):
    monkeypatch.setenv("SHOWTIME_WINE_PREFIX", "/tmp/custom-prefix")
    assert wine_prefix() == "/tmp/custom-prefix"


# ---------------------------------------------------------------------------
# Смоук-тесты: требуют собранного артефакта в dist/
# Сборка:  pipenv run python scripts/build.py [--target ...]
# Запуск:  pipenv run pytest tests/test_build.py -m build
# ---------------------------------------------------------------------------


def _artifact_for(target: str) -> Path | None:
    """Свежий артефакт цели: файл с наибольшим mtime, не последний по имени.

    По имени «последним» оказывается не тот файл: `showtime-0.0.6-alpha…`
    сортируется после `showtime-0.0.6-alpha-2-g…`, то есть смоук-тесты
    цепляли старую сборку с тега вместо только что собранной.
    """
    extension = ".exe" if target == "windows" else ".bin"
    candidates = list(DIST_DIR.glob(f"showtime-*.{target}.x64{extension}"))
    return max(candidates, key=lambda path: path.stat().st_mtime) if candidates else None


def _run_executable(executable: Path, extra_args: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
    """Запускает собранный бинарник. Qt — offscreen, чтобы не открывать окно."""
    env = os.environ.copy()
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    return subprocess.run(
        [str(executable), *extra_args],
        cwd=PROJECT_DIR,
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout,
    )


@pytest.mark.skipif(
    _artifact_for(current_os()) is None, reason="нет артефакта в dist/"
)
def test_artifact_creates_components_from_config(tmp_path):
    """Артефакт грузит класс компонента по строковой ссылке реестра.

    Полный старт приложения бесконечен, поэтому прогон ограничен по времени:
    важно, что до убийства успел появиться компонент и не было
    ModuleNotFoundError (регрессия: пакеты компонентов не попали в сборку).
    """
    config = tmp_path / "one-component.json"
    config.write_text(
        json.dumps(
            {"components": [{"type": "monitor_logger", "name": "probe"}], "connections": []}
        ),
        encoding="utf-8",
    )
    artifact = _artifact_for(current_os())
    env = os.environ.copy()
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    process = subprocess.Popen(
        [str(artifact), "--config", str(config), "--log", "info", "--allow-code"],
        cwd=PROJECT_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
        # onefile-бутлоадер запускает дочерний процесс: гасить нужно группу,
        # иначе communicate ждёт живой дочерний процесс и тест висит
        start_new_session=True,
    )
    try:
        output, _ = process.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        output, _ = process.communicate(timeout=30)
    assert "ModuleNotFoundError" not in output, output
    assert "component probe created" in output, output


@pytest.mark.skipif(_artifact_for("linux") is None, reason="нет linux-артефакта в dist/")
def test_linux_artifact_starts_and_validates_config():
    artifact = _artifact_for("linux")
    # --help должен отработать без зависаний
    result = _run_executable(artifact, ["--help"])
    assert result.returncode == 0, result.stderr
    assert "--config" in result.stdout


@pytest.mark.skipif(_artifact_for("linux") is None, reason="нет linux-артефакта в dist/")
def test_linux_artifact_rejects_broken_config(tmp_path):
    """Собранный бинарник использует ту же валидацию конфига: битый конфиг
    даёт ненулевой код выхода и сообщение об ошибке (а не запуск)."""
    artifact = _artifact_for("linux")
    broken_config = tmp_path / "broken.json"
    broken_config.write_text('{"components": [{"type": "nope"}]}', encoding="utf-8")
    result = _run_executable(artifact, ["--config", str(broken_config)], timeout=60)
    assert result.returncode != 0
    output = result.stdout + result.stderr
    # свежие артефакты (после рефакторинга валидации) печатают
    # человекочитаемый отчёт с путём; старые — хотя бы ValidationError
    fresh_report = "components.type" in output
    legacy_report = "ValidationError" in output or "Unknown field" in output or "Must be one of" in output
    assert fresh_report or legacy_report, output


@pytest.mark.skipif(
    _artifact_for("windows") is None or platform.system() != "Windows",
    reason="нет windows-артефакта или запущено не на windows",
)
def test_windows_artifact_starts():
    artifact = _artifact_for("windows")
    result = _run_executable(artifact, ["--help"])
    assert result.returncode == 0, result.stderr
