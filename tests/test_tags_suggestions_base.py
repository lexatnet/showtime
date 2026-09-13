"""Тесты базовых подсказок из хранилища метаданных (TagsSuggestionsStore.set_base)."""

from app.lib.component.ui.main.tags.suggestions import TagsSuggestionsStore


def test_set_base_appends_after_recent():
    """Базовые теги идут после недавних, дубли исключаются."""
    store = TagsSuggestionsStore()
    store.add(["recent.a"])
    result = store.set_base(["old.b", "recent.a"])
    assert result == ["recent", "recent.a", "old", "old.b"]


def test_set_base_replaces_previous_base():
    """Повторный set_base заменяет базу целиком (недавние не трогает)."""
    store = TagsSuggestionsStore()
    store.add(["old"])
    store.set_base(["a", "b"])
    result = store.set_base(["b", "c"])
    assert result == ["old", "b", "c"]


def test_set_base_empty_store():
    """На пустом хранилище set_base просто заполняет список."""
    store = TagsSuggestionsStore()
    assert store.set_base(["x", "y"]) == ["x", "y"]


def test_add_after_set_base_keeps_weight_order():
    """Новый недавний тег поднимается выше базовых, но не дублируется."""
    store = TagsSuggestionsStore()
    store.set_base(["base", "shared"])
    result = store.add(["new.shared"])
    assert result == ["new", "new.shared", "base", "shared"]


def test_set_base_returns_copy():
    """Внешняя мутация результата не портит хранилище."""
    store = TagsSuggestionsStore()
    snapshot = store.set_base(["a"])
    snapshot.append("injected")
    assert store.suggestions == ["a"]
