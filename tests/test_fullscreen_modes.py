"""Тесты этапа A2.5: полноэкранные режимы clean/panels и toggle_overlay."""

import pytest

from app.lib.component.ui.main.fullscreen_controller import FullscreenMode
from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import MainUIComponentConfig

_OVERLAY = {
    "layout": {
        "type": "grid",
        "rows": [{"stretch_factor": 1, "row": 0}],
        "columns": [{"stretch_factor": 1, "column": 0}],
        "areas": [
            {"name": "corner", "row": 0, "column": 0, "layout": {"type": "vbox"}}
        ],
    },
    "widgets": [{"type": "slides_stream_info", "area": "corner"}],
}

_DOCKS = {"widgets": [{"type": "bpm_info", "area": "left"}]}


def _load_window(main_window: dict) -> MainWindow:
    """MainWindow, конфиг которого прогнан через marshmallow-схему."""
    component: dict = {
        "name": "ui",
        "type": "ui_main",
        "main_window": main_window,
    }
    config = MainUIComponentConfigSchema().load(component)
    assert isinstance(config, MainUIComponentConfig)
    assert config.main_window is not None
    return MainWindow(config=config.main_window)


@pytest.fixture()
def window(qapp):
    """Окно с доками и оверлеем (конфиг по умолчанию clean)."""
    w = _load_window({"overlay": _OVERLAY, "docks": _DOCKS})
    yield w
    w.deleteLater()


class TestFullscreenVariants:
    def test_qt_keeps_docks_visible_in_fullscreen(self, window, qapp):
        """Проба-предпосылка: Qt сам НЕ скрывает доки при showFullScreen."""
        window.show()
        qapp.processEvents()
        window.showFullScreen()
        qapp.processEvents()
        assert window.docks["bpm_info"].isVisible()
        window.showMaximized()
        qapp.processEvents()

    def test_enter_fullscreen_clean_hides_docks(self, window, qapp):
        window.show()
        qapp.processEvents()
        window.enter_fullscreen_clean()
        qapp.processEvents()
        assert window._fullscreen_controller.is_fullscreen
        assert window._fullscreen_controller.mode is FullscreenMode.CLEAN
        assert not window.docks["bpm_info"].isVisible()
        # оверлей остаётся виден
        assert window.overlay.isVisible()
        window.exit_fullscreen()
        qapp.processEvents()
        assert window.docks["bpm_info"].isVisible()
        assert window.overlay.isVisible()

    def test_enter_fullscreen_panels_keeps_docks(self, window, qapp):
        window.show()
        qapp.processEvents()
        window.enter_fullscreen_panels()
        qapp.processEvents()
        assert window._fullscreen_controller.mode is FullscreenMode.PANELS
        assert window.docks["bpm_info"].isVisible()
        window.exit_fullscreen()
        qapp.processEvents()

    def test_switch_panels_to_clean_and_back(self, window, qapp):
        """Переключение вариантов в полноэкранном режиме не теряет доки."""
        window.show()
        qapp.processEvents()
        window.enter_fullscreen_panels()
        qapp.processEvents()
        window.enter_fullscreen_clean()
        qapp.processEvents()
        assert not window.docks["bpm_info"].isVisible()
        window.enter_fullscreen_panels()
        qapp.processEvents()
        assert window.docks["bpm_info"].isVisible()
        window.exit_fullscreen()
        qapp.processEvents()
        assert window.docks["bpm_info"].isVisible()

    def test_enter_fullscreen_uses_config_default(self, qapp):
        """fullscreen_default из конфига выбирает вариант enter_fullscreen."""
        window = _load_window(
            {
                "overlay": _OVERLAY,
                "docks": dict(_DOCKS, fullscreen_default="panels"),
            }
        )
        window.show()
        qapp.processEvents()
        window.enter_fullscreen()
        qapp.processEvents()
        assert window._fullscreen_controller.mode is FullscreenMode.PANELS
        assert window.docks["bpm_info"].isVisible()
        window.exit_fullscreen()
        qapp.processEvents()
        window.deleteLater()

    def test_legacy_window_fullscreen_still_works(self, qapp):
        """Окно без docks: fullscreen работает, скрытие доков не падает."""
        window = _load_window({"overlay": _OVERLAY})
        window.show()
        qapp.processEvents()
        window.enter_fullscreen_clean()
        qapp.processEvents()
        assert window._fullscreen_controller.mode is FullscreenMode.CLEAN
        window.exit_fullscreen()
        qapp.processEvents()
        window.deleteLater()


class TestToggleOverlay:
    def test_toggle_overlay_hides_and_shows(self, window, qapp):
        window.show()
        qapp.processEvents()
        assert window.overlay.isVisible()
        assert window.overlay_visible is True
        window.toggle_overlay()
        qapp.processEvents()
        assert not window.overlay.isVisible()
        assert window.overlay_visible is False
        # Display не затронут
        assert window.display.view.isVisible()
        window.toggle_overlay()
        qapp.processEvents()
        assert window.overlay.isVisible()
        assert window.overlay_visible is True

    def test_start_hidden_from_config(self, qapp):
        """overlay_visible=False в конфиге: оверлей скрыт при старте."""
        window = _load_window(
            {"overlay": _OVERLAY, "docks": dict(_DOCKS, overlay_visible=False)}
        )
        qapp.processEvents()
        assert window.overlay_visible is False
        assert not window.overlay.isVisible()
        window.toggle_overlay()
        assert window.overlay.isVisible()
        window.deleteLater()

    def test_toggle_without_overlay_is_noop(self, qapp):
        window = _load_window({"docks": _DOCKS})
        window.toggle_overlay()  # не падает
        assert window.overlay_visible is True
        window.deleteLater()


class TestShortcutWhitelist:
    def test_new_actions_in_whitelist(self):
        from app.lib.component.ui.main.shortcut_engine import ShortcutEngine

        for action in (
            "enter_fullscreen_clean",
            "enter_fullscreen_panels",
            "toggle_overlay",
        ):
            assert action in ShortcutEngine.ALLOWED_ACTIONS

    def test_triggers_parse(self):
        """Триггеры новых действий парсятся движком шорткатов."""
        from app.lib.component.ui.main.shortcut_engine import _trigger_steps

        for trigger in ("Ctrl+Shift+C", "Ctrl+Shift+P", "Ctrl+Shift+O"):
            assert _trigger_steps(trigger)
