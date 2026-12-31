"""Стор запомненных решений о запуске кода.

Проверяется без Qt и без приложения: файл, деградация при порче, лимит
записей, отзыв по пути и по отпечатку, расположение файла.
"""

import json
import os
import sys

import pytest

from app.lib.config import consent_store
from app.lib.config.consent_store import (
    DECISION_ALLOW,
    DECISION_DENY,
    MAX_ENTRIES,
    ConsentStore,
    consent_store_path,
    forget_target,
    format_entries,
    normalize_path,
)


class Clock:
    """Детерминированные метки времени для LRU и first_seen."""

    def __init__(self) -> None:
        self._tick = 0

    def __call__(self) -> str:
        self._tick += 1
        return f"2026-12-31T00:00:{self._tick:06d}Z"


@pytest.fixture
def clock(monkeypatch):
    """Подменить часы стора."""
    fake = Clock()
    monkeypatch.setattr(consent_store, "_now_iso", fake)
    return fake


def store_at(tmp_path) -> ConsentStore:
    """Стор во временном файле."""
    return ConsentStore(tmp_path / "code-consent.json")


def read_store(store: ConsentStore) -> dict:
    return json.loads(store.path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------
# расположение и базовое чтение


def test_missing_store_is_empty(tmp_path):
    store = store_at(tmp_path)
    assert store.decision("fp") is None
    assert store.entries() == []


def test_store_path_env_override(tmp_path, monkeypatch):
    target = tmp_path / "custom" / "store.json"
    monkeypatch.setenv(consent_store.STORE_ENV, str(target))
    assert consent_store_path() == target


@pytest.mark.skipif(sys.platform == "win32", reason="XDG only on POSIX")
def test_store_path_xdg(tmp_path, monkeypatch):
    monkeypatch.delenv(consent_store.STORE_ENV, raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert consent_store_path() == tmp_path / "showtime" / "code-consent.json"


# ---------------------------------------------------------------------
# запись и чтение


def test_remember_allow_roundtrip(tmp_path, clock):
    store = store_at(tmp_path)
    store.remember(
        "fp1",
        DECISION_ALLOW,
        path=str(tmp_path / "showtime-config.json"),
        app_version="2.4.0",
    )
    assert store.decision("fp1") == DECISION_ALLOW

    data = read_store(store)
    assert data["version"] == consent_store.STORE_VERSION
    entry = data["entries"]["fp1"]
    assert entry["decision"] == DECISION_ALLOW
    assert entry["first_seen"] == entry["last_seen"]
    assert entry["app_version"] == "2.4.0"
    assert entry["paths"] == [normalize_path(tmp_path / "showtime-config.json")]

    reopened = ConsentStore(store.path)
    assert reopened.decision("fp1") == DECISION_ALLOW


def test_remember_updates_existing_keeps_first_seen(tmp_path, clock):
    config_path = tmp_path / "config.json"
    store = store_at(tmp_path)
    store.remember("fp1", DECISION_ALLOW, path=str(config_path))
    first = store.entries()[0]

    store.remember("fp1", DECISION_DENY, path=str(config_path))
    entry = store.entries()[0]
    assert entry.decision == DECISION_DENY
    assert entry.first_seen == first.first_seen
    assert entry.last_seen != first.last_seen
    assert entry.paths == (normalize_path(config_path),)


def test_remember_merges_paths_without_duplicates(tmp_path, clock):
    first = tmp_path / "a" / "config.json"
    second = tmp_path / "b" / "config.json"
    store = store_at(tmp_path)
    store.remember("fp1", DECISION_ALLOW, path=str(first))
    store.remember("fp1", DECISION_ALLOW, path=str(second))
    store.remember("fp1", DECISION_ALLOW, path=str(first))
    assert store.entries()[0].paths == (
        normalize_path(first),
        normalize_path(second),
    )


def test_unknown_decision_rejected(tmp_path):
    store = store_at(tmp_path)
    with pytest.raises(ValueError):
        store.remember("fp1", "maybe")
    with pytest.raises(ValueError):
        store.remember("", DECISION_ALLOW)


def test_cap_evicts_oldest(tmp_path, clock):
    store = store_at(tmp_path)
    path = tmp_path / "config.json"
    for index in range(MAX_ENTRIES + 1):
        store.remember(f"fp{index:03d}", DECISION_ALLOW, path=str(path))
    entries = store.entries()
    assert len(entries) == MAX_ENTRIES
    assert store.decision("fp000") is None
    assert store.decision(f"fp{MAX_ENTRIES:03d}") == DECISION_ALLOW


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_store_file_mode_is_private(tmp_path, clock):
    store = store_at(tmp_path)
    store.remember("fp1", DECISION_ALLOW, path=str(tmp_path / "config.json"))
    assert os.stat(store.path).st_mode & 0o777 == 0o600


# ---------------------------------------------------------------------
# деградация при порче


def test_corrupt_file_is_backed_up_and_ignored(tmp_path, caplog):
    store = store_at(tmp_path)
    store.path.write_text("{not json", encoding="utf-8")
    with caplog.at_level("WARNING"):
        assert store.decision("fp1") is None
    backups = list(tmp_path.glob("code-consent.json.*.bak"))
    assert len(backups) == 1
    assert "unreadable" in caplog.text


def test_unsupported_version_is_backed_up(tmp_path):
    store = store_at(tmp_path)
    store.path.write_text(
        json.dumps({"version": 99, "entries": {"fp1": {"decision": "allow"}}}),
        encoding="utf-8",
    )
    assert store.decision("fp1") is None
    assert list(tmp_path.glob("code-consent.json.*.bak"))
    # после порчи стор работает как пустой и снова пишется
    store.remember("fp2", DECISION_ALLOW)
    assert read_store(store)["version"] == consent_store.STORE_VERSION


def test_invalid_entries_skipped_valid_kept(tmp_path, caplog):
    store = store_at(tmp_path)
    store.path.write_text(
        json.dumps(
            {
                "version": 1,
                "entries": {
                    "fp-bad": {"decision": "maybe"},
                    "fp-nondict": "allow",
                    "fp-ok": {
                        "decision": "allow",
                        "first_seen": "2026-01-01T00:00:00Z",
                        "last_seen": "2026-01-01T00:00:00Z",
                        "paths": ["/a/config.json"],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    with caplog.at_level("WARNING"):
        assert store.decision("fp-bad") is None
    assert store.decision("fp-nondict") is None
    assert store.decision("fp-ok") == DECISION_ALLOW
    assert "unknown decision" in caplog.text


def test_unwritable_store_does_not_raise(tmp_path, clock, caplog):
    blocker = tmp_path / "blocker"
    blocker.write_text("file, not a directory", encoding="utf-8")
    store = ConsentStore(blocker / "code-consent.json")
    with caplog.at_level("WARNING"):
        store.remember("fp1", DECISION_ALLOW, path=str(tmp_path / "config.json"))
    assert store.decision("fp1") == DECISION_ALLOW  # решение живёт в памяти
    assert "cannot save" in caplog.text


# ---------------------------------------------------------------------
# отзыв и показ


def test_forget_path_removes_only_matching(tmp_path, clock):
    first = tmp_path / "one" / "config.json"
    second = tmp_path / "two" / "config.json"
    store = store_at(tmp_path)
    store.remember("fp1", DECISION_DENY, path=str(first))
    store.remember("fp2", DECISION_ALLOW, path=str(second))

    assert store.forget_path(str(first)) == 1
    assert store.decision("fp1") is None
    assert store.decision("fp2") == DECISION_ALLOW
    assert store.forget_path(str(first)) == 0


def test_forget_fingerprint_and_clear(tmp_path, clock):
    store = store_at(tmp_path)
    store.remember("fp1", DECISION_ALLOW)
    store.remember("fp2", DECISION_DENY)
    assert store.forget_fingerprint("fp1") is True
    assert store.forget_fingerprint("fp1") is False
    assert store.decision("fp2") == DECISION_DENY
    assert store.clear() == 1
    assert store.entries() == []


def test_format_entries_and_forget_target(tmp_path, clock):
    config_path = tmp_path / "config.json"
    store = store_at(tmp_path)
    store.remember("fp-abcdef1234567890", DECISION_DENY, path=str(config_path))

    lines = format_entries(store)
    assert len(lines) == 1
    assert DECISION_DENY in lines[0]
    assert "fp-abcdef123" in lines[0]
    assert normalize_path(config_path) in lines[0]

    assert forget_target(store, "all") == 1
    assert format_entries(store) == []
