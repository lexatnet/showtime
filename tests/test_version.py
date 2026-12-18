"""Тесты версии приложения: аргумент --version, источник и проверка при сборке."""

import platform
import subprocess
import sys
from pathlib import Path

import pytest

from app.lib import version as app_version
from app.lib.args import parser
from scripts import build as build_script
from scripts import release as release_script

PROJECT_DIR = Path(__file__).resolve().parent.parent


def git_describe_version() -> str | None:
    """Ожидаемая версия из git; None, если git или теги недоступны."""
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--match=v*", "--abbrev=7"],
            cwd=PROJECT_DIR,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip().lstrip("v") or None


def test_version_matches_git_describe_in_source_tree():
    expected = git_describe_version()
    if expected is None:
        pytest.skip("git или теги недоступны")
    assert app_version.get_version() == expected


def test_version_falls_back_to_dev_without_git(monkeypatch):
    def no_git(*_args, **_kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(app_version.subprocess, "run", no_git)
    monkeypatch.setattr(app_version, "_build_version", lambda: None)
    assert app_version.get_version() == "dev"


def test_frozen_app_prefers_baked_version(monkeypatch):
    # в артефакте git-тега нет: используется версия, зашитая сборкой
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(app_version, "_build_version", lambda: "0.0.4-alpha")
    monkeypatch.setattr(app_version, "_git_version", lambda: None)
    assert app_version.get_version() == "0.0.4-alpha"


def test_version_argument_prints_version_and_exits(capsys):
    with pytest.raises(SystemExit) as exit_info:
        parser.parse_args(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"Showtime {app_version.get_version()}"


def test_help_lists_version_argument(capsys):
    with pytest.raises(SystemExit):
        parser.parse_args(["--help"])

    assert "--version" in capsys.readouterr().out


def test_version_matches_accepts_tag_with_and_without_v():
    assert build_script.version_matches("0.0.4-alpha", "v0.0.4-alpha")
    assert build_script.version_matches(" v0.0.4-alpha ", "0.0.4-alpha")
    # коммит после тега: сборка не того коммита
    assert not build_script.version_matches("0.0.4-alpha-1-gc8a7a20", "v0.0.4-alpha")


def test_ensure_expected_version_skips_without_expectation():
    build_script.ensure_expected_version("0.0.4-alpha", "v0.0.4-alpha")
    build_script.ensure_expected_version("0.0.4-alpha-1-gc8a7a20", None)


def test_ensure_expected_version_fails_when_head_is_past_tag():
    with pytest.raises(SystemExit, match="не совпадает с ожидаемой"):
        build_script.ensure_expected_version("0.0.4-alpha-1-gc8a7a20", "v0.0.4-alpha")


def test_release_artifact_path_uses_tag_without_v():
    assert release_script.artifact_path("v0.0.4-alpha", "linux").name == (
        "showtime-0.0.4-alpha.linux.x64.bin"
    )
    assert release_script.artifact_path("v0.0.4-alpha", "windows").name == (
        "showtime-0.0.4-alpha.windows.x64.exe"
    )


def _fake_artifact(tmp_path: Path, monkeypatch, output: str) -> None:
    """Подменить dist/ и положить исполняемый артефакт, печатающий output."""
    monkeypatch.setattr(release_script, "DIST_DIR", tmp_path)
    artifact = release_script.artifact_path("v0.0.4-alpha", "linux")
    artifact.write_text(f"#!/bin/sh\necho '{output}'\n", encoding="utf-8")
    artifact.chmod(0o755)


def test_verify_artifact_version_accepts_tag_version(tmp_path, monkeypatch):
    if platform.system().lower() != "linux":
        pytest.skip("проба запускает артефакт хостовой платформы")
    _fake_artifact(tmp_path, monkeypatch, "Showtime 0.0.4-alpha")

    release_script.verify_artifact_version("v0.0.4-alpha", "linux")


def test_verify_artifact_version_rejects_other_version(tmp_path, monkeypatch):
    if platform.system().lower() != "linux":
        pytest.skip("проба запускает артефакт хостовой платформы")
    _fake_artifact(tmp_path, monkeypatch, "Showtime 0.0.4-alpha-1-gc8a7a20")

    with pytest.raises(SystemExit, match="ожидалось"):
        release_script.verify_artifact_version("v0.0.4-alpha", "linux")


def test_verify_artifact_version_fails_without_artifact(tmp_path, monkeypatch):
    monkeypatch.setattr(release_script, "DIST_DIR", tmp_path)

    with pytest.raises(SystemExit, match="артефакт не найден"):
        release_script.verify_artifact_version("v0.0.4-alpha", "linux")


def test_build_writes_importable_version_module(tmp_path, monkeypatch):
    version_file = tmp_path / "_build_version.py"
    monkeypatch.setattr(build_script, "BUILD_VERSION_FILE", version_file)

    build_script.write_build_version("0.0.5-alpha")

    namespace = {}
    exec(
        compile(version_file.read_text(encoding="utf-8"), str(version_file), "exec"),
        namespace,
    )
    assert namespace["VERSION"] == "0.0.5-alpha"
