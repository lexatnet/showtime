"""Версия приложения: из сборки (артефакт) или из git-тега (исходники)."""

import subprocess
import sys
from pathlib import Path

# Последняя ступень цепочки «сборка → git-тег → ?»: маркер «запущено из
# голых исходников», когда нет ни файла сборки, ни git-тега. Нужна, чтобы
# get_version() всегда возвращала строку, а не None (она идёт в --version).
FALLBACK_VERSION = "dev"


def _git_version() -> str | None:
    """Версия из ``git describe --tags --match=v*``; None, если git недоступен.

    Версия описания совпадает с той, что берёт в имя артефакта
    ``scripts/build.py``: на теге — сам тег, дальше — ``<тег>-N-g<хеш>``.
    """
    # app/lib/version.py -> app/lib -> app -> src -> корень репозитория
    project_root = Path(__file__).resolve().parents[3]
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--match=v*", "--abbrev=7"],
            cwd=project_root,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip().lstrip("v") or None


def _build_version() -> str | None:
    """Версия, зашитая при сборке (``scripts/build.py`` → ``app/_build_version.py``)."""
    try:
        # pylint: disable-next=import-error,no-name-in-module
        from app._build_version import VERSION
    except ImportError:
        return None
    return VERSION or None


def get_version() -> str:
    """Версия showtime: сборка → git-тег → ``dev``.

    В артефакте git-тега нет: приоритет у зашитой при сборке версии.
    В исходниках наоборот — git-тег точнее, потому что файл сборки может
    остаться от прошлого прогона ``scripts/build.py``.
    """
    if getattr(sys, "frozen", False):
        return _build_version() or FALLBACK_VERSION
    return _git_version() or _build_version() or FALLBACK_VERSION
