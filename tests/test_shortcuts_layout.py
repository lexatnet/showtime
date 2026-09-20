"""Тесты раскладко-независимых шорткатов: нормализация и layout_map."""

from typing import Any

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent

from app.lib.component.ui.main.shortcut_engine import (
    CYRILLIC_TO_LATIN,
    ShortcutEngine,
    extend_layout_map,
)


class _Window:
    """Окно-пустышка: действия копятся в calls."""

    def __init__(self, calls: list[str]) -> None:
        self._calls = calls

    def installEventFilter(self, _filter) -> None:  # noqa: N802
        pass

    def toggle_pause(self) -> None:
        self._calls.append("pause")

    def display_next_slide(self) -> None:
        self._calls.append("next")

    def cancel_action(self) -> None:
        self._calls.append("cancel")


class _Shortcut:
    def __init__(self, trigger: str, action: str) -> None:
        self.trigger = trigger
        self.action = action
        self.script = None


def _key(key: int, modifiers=Qt.KeyboardModifier.NoModifier) -> QKeyEvent:
    return QKeyEvent(QEvent.Type.KeyPress, key, modifiers)


def _latin_key(letter: str) -> int:
    return ord(letter.upper())


def _cyrillic_key(letter: str) -> int:
    return ord(letter.upper())


def test_cyrillic_key_normalizes_to_latin():
    """B физически = И в ЙЦУКЕН: Key_CyrillicI нормализуется в Key_B."""
    assert CYRILLIC_TO_LATIN[_cyrillic_key("и")] == _latin_key("b")


def test_shortcut_fires_on_cyrillic_layout():
    """Триггер B срабатывает при нажатии кириллической И (та же клавиша)."""
    calls: list[str] = []
    window = _Window(calls)
    config = type(
        "Cfg", (), {"shortcuts": [_Shortcut("B", "toggle_pause")], "layout_map": {}}
    )()
    engine = ShortcutEngine(window, window, config)
    engine.create_shortcuts()
    engine.eventFilter(None, _key(_cyrillic_key("и")))
    assert calls == ["pause"]


def test_standard_key_cancel_is_escape():
    """StandardKey.Cancel = Esc: нажатие Escape срабатывает (регрессия:
    маппинг на Key_Cancel — мультимедийную клавишу — ломал Esc)."""
    calls: list[str] = []
    window = _Window(calls)
    config = type(
        "Cfg",
        (),
        {
            "shortcuts": [_Shortcut("StandardKey.Cancel", "cancel_action")],
            "layout_map": {},
        },
    )()
    engine = ShortcutEngine(window, window, config)
    engine.create_shortcuts()
    engine.eventFilter(None, _key(int(Qt.Key.Key_Escape)))
    assert calls == ["cancel"]


def test_esc_trigger_fires():
    """Явный триггер Esc срабатывает на Escape."""
    calls: list[str] = []
    window = _Window(calls)
    config = type(
        "Cfg",
        (),
        {"shortcuts": [_Shortcut("Esc", "display_next_slide")], "layout_map": {}},
    )()
    engine = ShortcutEngine(window, window, config)
    engine.create_shortcuts()
    engine.eventFilter(None, _key(int(Qt.Key.Key_Escape)))
    assert calls == ["next"]


def test_multiple_modifiers_exact_match():
    """Ctrl+Shift+F не срабатывает без обоих модификаторов и с ними."""
    calls: list[str] = []
    window = _Window(calls)
    config = type(
        "Cfg",
        (),
        {"shortcuts": [_Shortcut("Ctrl+Shift+F", "toggle_pause")], "layout_map": {}},
    )()
    engine = ShortcutEngine(window, window, config)
    engine.create_shortcuts()
    mods = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    engine.eventFilter(None, _key(_latin_key("f"), mods))
    assert calls == ["pause"]
    # без Shift — не срабатывает
    calls.clear()
    engine.eventFilter(
        None, _key(_latin_key("f"), Qt.KeyboardModifier.ControlModifier)
    )
    assert calls == []


def test_key_sequence_and_prefix_priority():
    """B B -> next сразу; одиночный B -> pause по таймауту."""
    calls: list[str] = []
    window = _Window(calls)
    config = type(
        "Cfg",
        (),
        {
            "shortcuts": [
                _Shortcut("B", "toggle_pause"),
                _Shortcut("B B", "display_next_slide"),
            ],
            "layout_map": {},
        },
    )()
    engine = ShortcutEngine(window, window, config)
    engine.create_shortcuts()
    # B B — последовательность срабатывает сразу
    engine.eventFilter(None, _key(_latin_key("b")))
    engine.eventFilter(None, _key(_latin_key("b")))
    assert calls == ["next"]
    # одиночный B — исполняется по таймауту накопления
    calls.clear()
    engine.eventFilter(None, _key(_latin_key("b")))
    engine._reset_sequence()
    assert calls == ["pause"]


def test_layout_map_extends_default():
    """Пользовательский layout_map дополняет таблицу и перезаписывает пары."""
    extend_layout_map({"t": "е", "z": "æ"})  # перезапись + новая пара
    # перезаписанная: Key_CyrillicIE (е) -> Key_T
    assert CYRILLIC_TO_LATIN[_cyrillic_key("е")] == _latin_key("t")
    # новая: æ -> Z
    assert CYRILLIC_TO_LATIN[_cyrillic_key("æ")] == _latin_key("z")
    calls: list[str] = []
    window = _Window(calls)
    config = type(
        "Cfg", (), {"shortcuts": [_Shortcut("T", "toggle_pause")], "layout_map": {}}
    )()
    engine = ShortcutEngine(window, window, config)
    engine.create_shortcuts()
    engine.eventFilter(None, _key(_cyrillic_key("е")))
    assert calls == ["pause"]


def test_config_schema_accepts_layout_map():
    """marshmallow-схема main_window принимает layout_map."""
    from app.lib.config.component.ui.main.schema import (
        MainUIMainWindowConfigSchema,
    )

    data: dict[str, Any] = {"layout_map": {"b": "и", "q": "й"}}
    loaded = MainUIMainWindowConfigSchema().load(data)
    assert loaded.layout_map == {"b": "и", "q": "й"}
    # без секции — пустой словарь
    empty = MainUIMainWindowConfigSchema().load({})
    assert empty.layout_map == {}
