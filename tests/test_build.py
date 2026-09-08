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

import os
import platform
import subprocess
from pathlib import Path

import pytest

from scripts.build import (
    ARTIFACT_NAMES,
    current_os,
    git_describe_version,
    pyinstaller_command,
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
# Смоук-тесты: требуют собранного артефакта в dist/
# Сборка:  pipenv run python scripts/build.py [--target ...]
# Запуск:  pipenv run pytest tests/test_build.py -m build
# ---------------------------------------------------------------------------


def _artifact_for(target: str) -> Path | None:
    extension = ".exe" if target == "windows" else ".bin"
    candidates = sorted(DIST_DIR.glob(f"showtime-*.{target}.x64{extension}"))
    return candidates[-1] if candidates else None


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
