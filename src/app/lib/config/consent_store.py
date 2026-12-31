r"""Запомненные решения о запуске кода из конфига или пакета.

Стор хранит ответы пользователя на вопрос гейта согласия
(``app.lib.config.code_consent``) и не требует Qt: читает и пишет один
JSON-файл в пользовательском каталоге конфигурации.

Правила:

- ключ записи — отпечаток ``config.json`` и всех кодовых файлов
  (``Config.code_fingerprint``): правка конфига или скрипта меняет ключ и
  возвращает вопрос;
- путь конфига в записи — только метаданные (для показа и отзыва), не ключ:
  переезд папки согласие не сбрасывает;
- запоминается и разрешение (``allow``), и отказ (``deny``);
- стор не может помешать запуску: битый файл или неизвестная версия
  уезжают в ``.bak`` с предупреждением, ошибка записи — предупреждение;
- решений не больше ``MAX_ENTRIES``, самые давние вытесняются.

Расположение: ``$XDG_CONFIG_HOME/showtime/code-consent.json`` (или
``~/.config/...``), на Windows — ``%APPDATA%\\showtime\\code-consent.json``.
Переопределение файла целиком — переменная окружения
``SHOWTIME_CONSENT_STORE`` (тесты и пробы; в пакет и конфиг не попадает).
"""

import json
import logging
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .atomic_write import write_json_atomic

logger = logging.getLogger(__name__)

STORE_VERSION = 1
STORE_ENV = "SHOWTIME_CONSENT_STORE"
STORE_NAME = "code-consent.json"
APP_DIR_NAME = "showtime"
MAX_ENTRIES = 50

DECISION_ALLOW = "allow"
DECISION_DENY = "deny"
DECISIONS = (DECISION_ALLOW, DECISION_DENY)


def consent_store_path() -> Path:
    """Путь к файлу стора по платформе или из ``SHOWTIME_CONSENT_STORE``."""
    override = os.environ.get(STORE_ENV)
    if override:
        return Path(override).expanduser()
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Roaming"
        return root / APP_DIR_NAME / STORE_NAME
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".config"
    return root / APP_DIR_NAME / STORE_NAME


@dataclass(frozen=True)
class ConsentRecord:
    """Одно запомненное решение (ключ — ``fingerprint``)."""

    fingerprint: str
    decision: str
    first_seen: str
    last_seen: str
    paths: tuple[str, ...] = ()
    app_version: str = ""


def normalize_path(path: str | os.PathLike[str]) -> str:
    """Привести путь конфига к виду, в котором он хранится и сравнивается."""
    return str(Path(path).expanduser().resolve())


def _now_iso() -> str:
    """Текущее UTC-время в ISO 8601 с микросекундами (сортируется строкой)."""
    moment = datetime.now(timezone.utc)
    return moment.isoformat(timespec="microseconds").replace("+00:00", "Z")


class ConsentStore:
    """Файловый стор решений; лениво читает файл, никогда не падает наружу."""

    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        """Запомнить путь стора (по умолчанию — платформенный)."""
        self._path = (
            Path(path).expanduser() if path is not None else consent_store_path()
        )
        self._entries: dict[str, ConsentRecord] | None = None

    @property
    def path(self) -> Path:
        """Файл стора."""
        return self._path

    def decision(self, fingerprint: str | None) -> str | None:
        """Запомненное решение для отпечатка или ``None``."""
        if not fingerprint:
            return None
        record = self._load().get(fingerprint)
        return record.decision if record is not None else None

    def entries(self) -> list[ConsentRecord]:
        """Все записи, свежие сверху."""
        records = list(self._load().values())
        records.sort(key=lambda record: record.last_seen, reverse=True)
        return records

    def remember(
        self,
        fingerprint: str,
        decision: str,
        *,
        path: str | os.PathLike[str] = "",
        app_version: str = "",
    ) -> None:
        """Запомнить решение по отпечатку и сохранить стор.

        Args:
            fingerprint: отпечаток конфига и кодовых файлов.
            decision: ``allow`` или ``deny``.
            path: путь конфига/пакета — метаданные для показа и отзыва.
            app_version: версия приложения — метаданные.

        Raises:
            ValueError: неизвестное решение.
        """
        if decision not in DECISIONS:
            raise ValueError(f"unknown consent decision: {decision!r}")
        if not fingerprint:
            raise ValueError("fingerprint must not be empty")
        entries = self._load()
        now = _now_iso()
        previous = entries.get(fingerprint)
        paths = list(previous.paths) if previous is not None else []
        if path:
            normalized = normalize_path(path)
            if normalized not in paths:
                paths.append(normalized)
        entries[fingerprint] = ConsentRecord(
            fingerprint=fingerprint,
            decision=decision,
            first_seen=previous.first_seen if previous is not None else now,
            last_seen=now,
            paths=tuple(paths),
            app_version=app_version
            or (previous.app_version if previous is not None else ""),
        )
        self._prune(entries)
        self._save()

    def forget_path(self, path: str | os.PathLike[str]) -> int:
        """Удалить решения, записанные для этого пути конфига; вернуть число."""
        target = normalize_path(path)
        entries = self._load()
        doomed = [fp for fp, rec in entries.items() if target in rec.paths]
        return self._forget(doomed)

    def forget_fingerprint(self, fingerprint: str) -> bool:
        """Удалить решение по отпечатку; True, если запись была."""
        if not fingerprint:
            return False
        entries = self._load()
        if fingerprint not in entries:
            return False
        return self._forget([fingerprint]) == 1

    def clear(self) -> int:
        """Удалить все решения; вернуть число удалённых записей."""
        return self._forget(list(self._load()))

    def _forget(self, fingerprints: Iterable[str]) -> int:
        """Удалить записи по списку отпечатков и сохранить стор."""
        entries = self._load()
        removed = 0
        for fingerprint in fingerprints:
            if entries.pop(fingerprint, None) is not None:
                removed += 1
        if removed:
            self._save()
        return removed

    def _prune(self, entries: dict[str, ConsentRecord]) -> None:
        """Оставить не больше ``MAX_ENTRIES`` самых свежих записей."""
        if len(entries) <= MAX_ENTRIES:
            return
        ordered = sorted(entries.values(), key=lambda record: record.last_seen)
        for record in ordered[: len(entries) - MAX_ENTRIES]:
            entries.pop(record.fingerprint, None)

    def _load(self) -> dict[str, ConsentRecord]:
        """Прочитать файл (один раз за жизнь объекта); ошибки — пустой стор."""
        if self._entries is not None:
            return self._entries
        self._entries = {}
        if not self._path.is_file():
            return self._entries
        try:
            with open(self._path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as error:
            self._backup(f"unreadable ({error})")
            return self._entries
        if not isinstance(data, dict) or data.get("version") != STORE_VERSION:
            version = data.get("version") if isinstance(data, dict) else None
            self._backup(f"unsupported version {version!r}")
            return self._entries
        self._entries = self._parse_entries(data.get("entries"))
        self._prune(self._entries)
        return self._entries

    def _parse_entries(self, raw: Any) -> dict[str, ConsentRecord]:
        """Разобрать записи; невалидные пропускаются с предупреждением."""
        entries: dict[str, ConsentRecord] = {}
        if not isinstance(raw, dict):
            logger.warning("consent store %s: entries are not an object", self._path)
            return entries
        for fingerprint, item in raw.items():
            record = self._parse_entry(fingerprint, item)
            if record is not None:
                entries[record.fingerprint] = record
        return entries

    def _parse_entry(self, fingerprint: Any, item: Any) -> ConsentRecord | None:
        """Разобрать одну запись или вернуть ``None``."""
        if not isinstance(fingerprint, str) or not fingerprint:
            logger.warning("consent store %s: bad fingerprint key", self._path)
            return None
        if not isinstance(item, dict):
            logger.warning(
                "consent store %s: entry %s is not an object",
                self._path,
                fingerprint[:12],
            )
            return None
        decision = item.get("decision")
        if decision not in DECISIONS:
            logger.warning(
                "consent store %s: entry %s has unknown decision %r",
                self._path,
                fingerprint[:12],
                decision,
            )
            return None
        paths = item.get("paths")
        if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            paths = []
        return ConsentRecord(
            fingerprint=fingerprint,
            decision=str(decision),
            first_seen=str(item.get("first_seen") or ""),
            last_seen=str(item.get("last_seen") or ""),
            paths=tuple(paths),
            app_version=str(item.get("app_version") or ""),
        )

    def _backup(self, reason: str) -> None:
        """Убрать испорченный файл в ``.bak`` и начать с пустого стора."""
        backup = self._path.with_name(f"{self._path.name}.{_now_iso()}.bak")
        try:
            os.replace(self._path, backup)
        except OSError as error:
            logger.warning(
                "consent store %s: %s; cannot move aside: %s",
                self._path,
                reason,
                error,
            )
            return
        logger.warning("consent store %s: %s; moved to %s", self._path, reason, backup)

    def _save(self) -> None:
        """Записать стор атомарно; ошибки — предупреждение, не исключение."""
        entries = self._entries or {}
        data = {
            "version": STORE_VERSION,
            "entries": {
                record.fingerprint: {
                    "decision": record.decision,
                    "first_seen": record.first_seen,
                    "last_seen": record.last_seen,
                    "paths": list(record.paths),
                    "app_version": record.app_version,
                }
                for record in sorted(
                    entries.values(), key=lambda record: record.last_seen
                )
            },
        }
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            write_json_atomic(self._path, data)
        except OSError as error:
            logger.warning(
                "consent store %s: cannot save decision: %s", self._path, error
            )


def format_entries(store: ConsentStore) -> list[str]:
    """Строки для ``--consent list``: решение, дата, отпечаток, пути."""
    lines: list[str] = []
    for record in store.entries():
        paths = ", ".join(record.paths) if record.paths else "-"
        lines.append(
            f"{record.decision:<5}  {record.last_seen}  "
            f"{record.fingerprint[:12]}  {paths}"
        )
    return lines


def forget_target(store: ConsentStore, target: str) -> int:
    """Удалить решение по пути конфига или все (``all``); вернуть число."""
    if target == "all":
        return store.clear()
    return store.forget_path(target)


__all__ = [
    "ConsentRecord",
    "ConsentStore",
    "DECISION_ALLOW",
    "DECISION_DENY",
    "DECISIONS",
    "MAX_ENTRIES",
    "STORE_ENV",
    "STORE_VERSION",
    "consent_store_path",
    "format_entries",
    "forget_target",
    "normalize_path",
]
