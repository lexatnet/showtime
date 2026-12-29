"""Конфиг без секции docks: меню панелей и «Применить» не падают.

Регрессия (traceback из живого запуска на showtime-config.pics.json):
контекстное меню предлагало панели, а toggle_dock падал на assert
`self.config.docks is not None`; меню-бар «Панели» отсутствовало целиком;
apply_config с docks на окно без docks падал в _restore_dock_state, а при
наличии старой секции восстанавливал СТАРЫЙ dock_state.
"""

import pytest

from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import MainUIWidgetType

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

_BPM_LEFT = {"widgets": [{"type": "bpm_info", "area": "left"}]}
_BEAT_BOTTOM = {"widgets": [{"type": "beat_info", "area": "bottom"}]}


def _load_window(main_window: dict | None) -> MainWindow:
    """Окно из секции main_window (None — конфига окна нет вовсе)."""
    if main_window is None:
        return MainWindow(config=None)
    component: dict = {"name": "ui", "type": "ui_main", "main_window": main_window}
    config = MainUIComponentConfigSchema().load(component)
    assert config.main_window is not None
    return MainWindow(config=config.main_window)


def _full_config(main_window: dict) -> dict:
    """Полный конфиг-словарь для apply_config (только ui_main-компонент)."""
    return {
        "components": [{"name": "ui", "type": "ui_main", "main_window": main_window}],
        "connections": [],
    }


def _docked_state(docks: dict) -> str:
    """base64 saveState окна с раскладкой ``docks`` (прикреплённые панели)."""
    window = _load_window({"overlay": _OVERLAY, "docks": docks})
    window.show()
    state = window.collect_dock_state()
    assert state is not None
    window.deleteLater()
    return state


@pytest.fixture()
def bare_window(qapp):
    """Окно без секции docks — как showtime-config.pics.json."""
    w = _load_window({"overlay": _OVERLAY})
    w.show()
    qapp.processEvents()
    yield w
    w.deleteLater()


class TestDocksWithoutSection:
    def test_menu_bar_has_panels_menu(self, bare_window):
        """Меню-бар «Панели» есть и на конфиге без секции docks."""
        from PySide6.QtWidgets import QMenu

        menus = [a for a in bare_window.menuBar().actions() if a.text() == "&Panels"]
        assert len(menus) == 1
        menu = menus[0].menu()
        assert isinstance(menu, QMenu)
        menu.aboutToShow.emit()
        bpm_action = next(
            a for a in menu.actions() if a.objectName() == "docks_menu/bpm_info"
        )
        assert not bpm_action.isChecked()

    def test_hidden_docks_are_synced_with_factory(self, bare_window):
        """ensure_docks_config контроллера связывает docks окна со словарём фабрики."""
        docks_config = bare_window.dock_layout.ensure_docks_config()
        assert docks_config is not None
        assert bare_window.config is not None
        assert bare_window.config.docks is docks_config
        assert docks_config.overlay_visible == bare_window.overlay_visible
        assert bare_window.docks is bare_window._dock_factory.docks

    def test_toggle_from_menu_bar_creates_section(self, bare_window, qapp):
        """Включение панели из меню-бара создаёт секцию и саму панель."""
        from PySide6.QtWidgets import QMenu

        menu = next(
            a for a in bare_window.menuBar().actions() if a.text() == "&Panels"
        ).menu()
        assert isinstance(menu, QMenu)
        menu.aboutToShow.emit()
        action = next(
            a for a in menu.actions() if a.objectName() == "docks_menu/bpm_info"
        )
        action.setChecked(True)
        qapp.processEvents()
        assert set(bare_window.docks) == {"bpm_info"}
        assert bare_window.config is not None
        assert bare_window.config.docks is not None
        assert [p.id for p in bare_window.config.docks.panels] == ["bpm_info"]

    def test_toggle_from_context_menu_adds_panel(self, bare_window, qapp):
        """Пункт контекстного меню добавляет панель (END STATE, не сигнал).

        Исключение в Qt-слоте тонет в stderr, поэтому регрессия видна
        только по состоянию окна.
        """
        from PySide6.QtWidgets import QMenu

        from app.lib.component.ui.main.context_menu import build_context_menu

        menu = QMenu()
        build_context_menu(bare_window, menu)
        panels = next(a for a in menu.actions() if a.text() == "&Panels").menu()
        assert panels is not None
        bpm = next(a for a in panels.actions() if a.text() == "BPM")
        bpm.setChecked(True)
        qapp.processEvents()
        assert set(bare_window.docks) == {"bpm_info"}
        assert bare_window.docks["bpm_info"].isVisible()
        assert bare_window.bpm_info_widget is not None
        menu.deleteLater()

    def test_toggle_without_main_window_config_is_noop(self, qapp):
        """Конфига окна нет вовсе: toggle_dock молча ничего не делает."""
        window = _load_window(None)
        window.show()
        qapp.processEvents()
        for widget_type in (
            MainUIWidgetType.BPM_INFO,
            MainUIWidgetType.BEAT_INFO,
        ):
            window.toggle_dock(True, widget_type)
            window.toggle_dock(False, widget_type)
        assert window.docks == {}
        assert window.config is None
        window.deleteLater()

    def test_toggle_off_without_section_is_noop(self, bare_window):
        """Снятие панели, которой нет: без исключения и без секции."""
        bare_window.toggle_dock(False, MainUIWidgetType.BPM_INFO)
        assert bare_window.config is not None
        assert bare_window.config.docks is None

    def test_close_writes_dock_state_for_lazy_section(self, bare_window, qapp):
        """closeEvent кладёт dock_state в лениво созданную секцию."""
        bare_window.toggle_dock(True, MainUIWidgetType.BPM_INFO)
        qapp.processEvents()
        bare_window.close()
        assert bare_window.config is not None
        assert bare_window.config.docks is not None
        assert bare_window.config.docks.dock_state is not None


class TestApplyDocks:
    def test_apply_docks_on_window_without_docks(self, bare_window, qapp):
        """«Применить» с docks на окно без docks: панели созданы, не падает."""
        bare_window.apply_config(
            _full_config({"overlay": _OVERLAY, "docks": _BPM_LEFT})
        )
        qapp.processEvents()
        assert set(bare_window.docks) == {"bpm_info"}
        assert bare_window.config is not None
        assert bare_window.config.docks is not None
        assert bare_window.config.docks.widgets[0].type.value == "bpm_info"

    def test_apply_without_docks_section_keeps_panels(self, qapp):
        """Секция docks отсутствует в новом конфиге — панели не трогаются.

        Семантика та же, что у overlay: «секции нет» = не менять, а не
        «снести». Снос — при старте с конфигом без docks.
        """
        window = _load_window({"overlay": _OVERLAY, "docks": _BPM_LEFT})
        window.show()
        qapp.processEvents()
        window.apply_config(_full_config({"overlay": _OVERLAY}))
        qapp.processEvents()
        assert set(window.docks) == {"bpm_info"}
        assert window.config is not None
        assert window.config.docks is not None
        window.deleteLater()

    def test_apply_uses_new_dock_state(self, qapp):
        """Раскладка берётся из НОВОГО dock_state, а не из старого.

        Проба на плавающей панели: старый dock_state — bpm плавающая,
        новый — прикреплённая слева; после apply панель должна быть
        прикреплена (до фикса оставалась плавающей).
        """
        floating = _load_window({"overlay": _OVERLAY, "docks": _BPM_LEFT})
        floating.show()
        floating.docks["bpm_info"].setFloating(True)
        qapp.processEvents()
        old_state = floating.collect_dock_state()
        assert old_state is not None
        floating.deleteLater()
        new_state = _docked_state(_BPM_LEFT)
        assert new_state != old_state

        window = _load_window(
            {"overlay": _OVERLAY, "docks": {**_BPM_LEFT, "dock_state": old_state}}
        )
        window.show()
        qapp.processEvents()
        assert window.docks["bpm_info"].isFloating()
        window.apply_config(
            _full_config(
                {
                    "overlay": _OVERLAY,
                    "docks": {**_BPM_LEFT, "dock_state": new_state},
                }
            )
        )
        qapp.processEvents()
        assert not window.docks["bpm_info"].isFloating()
        window.deleteLater()

    def test_apply_docks_keeps_widget_registry(self, bare_window, qapp):
        """После «Применить» проброс состояния идёт в живую панель."""
        bare_window.apply_config(
            _full_config({"overlay": _OVERLAY, "docks": _BEAT_BOTTOM})
        )
        qapp.processEvents()
        assert bare_window.beat_info_widget is not None
        assert bare_window.beat_info_widget.parent() is not None
