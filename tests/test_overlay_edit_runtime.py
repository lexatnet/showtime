"""Тесты этапа L5: runtime-правка раскладки (UC14-UC16)."""

import copy

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QEvent, QPointF, Qt

from app.lib.component.ui.main.main_window import MainWindow
from app.lib.component.ui.main.overlay_editor import (
    OVERLAY_DRAG_MIME,
    OverlayEditorController,
)
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import MainUIWidgetType

_OVERLAY = {
    "layout": {
        "type": "vbox",
        "areas": [
            {"name": "top", "layout": {"type": "vbox"}},
            {"name": "bottom", "layout": {"type": "vbox"}},
        ],
    },
    "widgets": [{"type": "bpm_info", "area": "top"}],
}


def _load_window(overlay: dict) -> MainWindow:
    config = MainUIComponentConfigSchema().load(
        {"name": "ui", "type": "ui_main", "main_window": {"overlay": overlay}}
    )
    return MainWindow(config=config.main_window)


@pytest.fixture()
def editor(qapp):
    """Контроллер поверх окна в режиме редактирования."""
    window = _load_window(dict(_OVERLAY))
    controller = window._overlay_editor
    controller.enter()
    controller.confirm_removals = False
    yield controller
    if controller.is_editing:
        controller.cancel()
    window.deleteLater()


@pytest.fixture()
def editor_embedded(qapp):
    window = _load_window(dict(_OVERLAY, display_area="bottom"))
    controller = window._overlay_editor
    controller.enter()
    controller.confirm_removals = False
    yield controller
    if controller.is_editing:
        controller.cancel()
    window.deleteLater()


class TestEnterMode:
    """UC14: рамки секций видимы, взаимодействия дисплея отключены."""

    def test_frames_on(self, editor):
        overlay = editor._window.overlay
        assert overlay is not None
        assert overlay.debug is True
        for area in overlay.areas.values():
            assert area.debug is True
            assert area.acceptDrops()

    def test_display_mouse_suppressed(self, qapp):
        window = _load_window(dict(_OVERLAY, display_area="bottom"))
        controller = window._overlay_editor
        assert window._display is not None
        view = window._display.view
        # pylint: disable-next=no-name-in-module
        from PySide6.QtGui import QMouseEvent

        event = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(10, 10),
            QPointF(10, 10),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        # вне режима фильтр не установлен — событие проходит
        assert controller.eventFilter(view, QEvent(QEvent.Type.None_)) is False
        controller.enter()
        assert controller.eventFilter(view, event) is True
        controller.cancel()
        window.deleteLater()

    def test_cancel_restores_original(self, editor):
        window = editor._window
        before = editor._dump_overlay(window.config.overlay)
        editor.split_zone("top", "vertical")
        editor.cancel()
        after = editor._dump_overlay(window.config.overlay)
        assert after == before
        assert not editor.is_editing
        overlay = window.overlay
        assert overlay is not None
        assert overlay.debug is False

    def test_file_not_written(self, editor, tmp_path, monkeypatch):
        """UC15/UC16: правки не трогают файл (persist — только через Save)."""
        window = editor._window
        path = tmp_path / "cfg.json"
        path.write_text("{}", encoding="utf-8")
        window.config_path = str(path)
        original_text = path.read_text(encoding="utf-8")
        editor.split_zone("top", "horizontal")
        editor.commit()
        assert path.read_text(encoding="utf-8") == original_text


class TestZoneOps:
    """UC15: операции ядра поверх working-copy, rebuild после каждой."""

    def test_split(self, editor):
        editor.split_zone("top", "horizontal")
        names = editor.model.area_names()
        assert any(n.startswith("top-") for n in names)
        overlay = editor._window.overlay
        assert overlay is not None
        assert any(n.startswith("top-") for n in overlay.areas)

    def test_insert(self, editor):
        new_name = editor.insert_zone("top", "after")
        assert new_name in editor.model.area_names()

    def test_rename(self, editor):
        editor.rename_zone("top", "header")
        assert "header" in editor.model.area_names()
        widgets = editor.model.overlay.widgets
        assert widgets[0].area == "header"

    def test_remove_subtree(self, editor):
        removed = editor.remove_zone("top")
        assert removed == [MainUIWidgetType.BPM_INFO]
        assert "top" not in editor.model.area_names()

    def test_place_widget_unique(self, editor):
        editor.place_widget(MainUIWidgetType.BEAT_INFO, "bottom")
        editor.place_widget(MainUIWidgetType.SPACER, "bottom")
        assert editor.move_widget_guarded(MainUIWidgetType.SPACER, "top")
        # дубликат типа в другой зоне запрещён моделью
        assert editor.place_widget(MainUIWidgetType.BPM_INFO, "bottom") is False

    def test_unknown_zone_warning_no_crash(self, editor):
        assert editor.split_zone("no-such", "horizontal") is False
        assert editor.model is not None

    def test_op_rebuilds_with_frames(self, editor):
        editor.split_zone("top", "horizontal")
        overlay = editor._window.overlay
        assert overlay is not None
        assert overlay.debug is True
        for name, area in overlay.areas.items():
            assert area.acceptDrops(), name


class TestDisplayPlacement:
    """UC17/UC15: дисплей можно перенести в другую зону в runtime."""

    def test_place_and_move_display(self, editor_embedded):
        window = editor_embedded._window
        editor_embedded.place_display("top")
        overlay = window.overlay
        assert overlay is not None
        assert window._display.view.parentWidget() is overlay.areas["top"]
        editor_embedded.clear_display()
        overlay = window.overlay
        assert overlay is not None
        assert window._display.view.parentWidget() is window._central_widget


class TestCommitCancel:
    """UC16: Применить — DTO окна; Отмена — исходная раскладка."""

    def test_commit_updates_window_config(self, editor):
        window = editor._window
        editor.split_zone("top", "horizontal")
        dumped = editor.commit()
        assert dumped is not None
        assert not editor.is_editing
        raw = MainUIComponentConfigSchema().load(
            {"name": "ui", "type": "ui_main", "main_window": {"overlay": dumped}}
        )
        assert raw is not None
        overlay = window.overlay
        assert overlay is not None
        assert any(n.startswith("top-") for n in overlay.areas)

    def test_commit_keeps_embedded_display(self, editor_embedded):
        window = editor_embedded._window
        editor_embedded.split_zone("top", "horizontal")
        editor_embedded.commit()
        overlay = window.overlay
        assert overlay is not None
        assert window._display.view.parentWidget() is overlay.areas["bottom"]

    def test_menu_actions_commit_cancel(self, editor, qapp, monkeypatch):
        window = editor._window
        calls: list = []
        monkeypatch.setattr(
            window, "finish_overlay_edit", lambda apply: calls.append(apply)
        )
        from PySide6.QtWidgets import QMenu

        menu = QMenu()
        editor.fill_zone_menu(menu, "top")
        texts = [a.text() for a in menu.actions() if a.text()]
        assert "Применить" in texts and "Отмена" in texts
        for action in menu.actions():
            if action.text() == "Применить":
                action.trigger()
        assert calls == [True]


class TestContextMenuOnZone:
    """Правая кнопка на зоне/дисплее открывает меню зоны."""

    def test_context_menu_event_on_area(self, editor, qapp, monkeypatch):
        opened: list = []
        monkeypatch.setattr(
            editor, "_show_zone_menu", lambda name, gpos: opened.append(name)
        )
        overlay = editor._window.overlay
        assert overlay is not None
        area = overlay.areas["bottom"]
        # фильтр перехватывает ContextMenu и открывает меню зоны
        assert editor.eventFilter(area, QEvent(QEvent.Type.ContextMenu)) is True
        assert opened == ["bottom"]

    def test_context_menu_event_on_display(self, editor_embedded, qapp, monkeypatch):
        opened: list = []
        monkeypatch.setattr(
            editor_embedded, "_show_zone_menu", lambda name, gpos: opened.append(name)
        )
        window = editor_embedded._window
        assert window._display is not None
        view = window._display.view
        assert (
            editor_embedded.eventFilter(view, QEvent(QEvent.Type.ContextMenu)) is True
        )
        assert opened == ["bottom"]


class TestDnDStillWorks:
    """DnD виджетов между зонами продолжает работать (UC11 в runtime)."""

    def test_drop_moves_widget(self, editor):
        assert editor.move_widget_guarded(MainUIWidgetType.BPM_INFO, "bottom")
        widgets = editor.model.overlay.widgets
        assert widgets[0].area == "bottom"
        assert OVERLAY_DRAG_MIME  # константа на месте
