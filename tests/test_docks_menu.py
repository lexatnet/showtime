"""Тесты этапа A4: меню «Панели» — добавить/убрать dock-панель на лету."""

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


def _load_window(main_window: dict) -> MainWindow:
    component: dict = {"name": "ui", "type": "ui_main", "main_window": main_window}
    config = MainUIComponentConfigSchema().load(component)
    assert config.main_window is not None
    return MainWindow(config=config.main_window)


@pytest.fixture()
def window(qapp):
    """Окно с одной dock-панелью (bpm_info слева) и меню."""
    w = _load_window(
        {
            "overlay": _OVERLAY,
            "docks": {"widgets": [{"type": "bpm_info", "area": "left"}]},
        }
    )
    w.show()
    qapp.processEvents()
    yield w
    w.deleteLater()


class TestDocksMenu:
    def test_menu_built(self, window):
        """Меню «Панели» построено, чекбокс соответствует наличию панели."""
        from PySide6.QtWidgets import QMenu

        menus = [
            a for a in window.menuBar().actions() if a.text() == "&Панели"
        ]
        assert len(menus) == 1
        menu = menus[0].menu()
        assert isinstance(menu, QMenu)
        titles = [action.text() for action in menu.actions()]
        assert "BPM" in titles
        bpm_action = next(
            a for a in menu.actions() if a.objectName() == "docks_menu/bpm_info"
        )
        assert bpm_action.isChecked()

    def test_menu_without_docks_section(self, qapp):
        """Конфиг без docks (pics-конфиг): меню строится, панели доступны.

        Раньше меню не строилось вовсе и панели нельзя было включить
        ниоткуда; теперь первое включение создаёт секцию лениво
        (детали — tests/test_docks_lazy_config.py).
        """
        window = _load_window({"overlay": _OVERLAY})
        from PySide6.QtWidgets import QMenu

        menus = [a for a in window.menuBar().actions() if a.text() == "&Панели"]
        assert len(menus) == 1
        menu = menus[0].menu()
        assert isinstance(menu, QMenu)
        actions = [a for a in menu.actions() if a.isCheckable()]
        assert actions
        assert not any(a.isChecked() for a in actions)
        window.deleteLater()


class TestToggleDock:
    def test_remove_and_readd(self, window, qapp):
        """Убрать панель через toggle, вернуть, виджет переиспользуется."""
        widget = window.docks["bpm_info"].widget()
        window.toggle_dock(False, MainUIWidgetType.BPM_INFO)
        qapp.processEvents()
        assert "bpm_info" not in window.docks
        assert window.bpm_info_widget is None
        # конфиг-запись убрана
        assert window.config is not None
        assert window.config.docks is not None
        assert window.config.docks.widgets == []
        # виджет жив в реестре фабрики
        from app.lib.component.ui.main.dock_factory import DOCK_TITLES_BY_TYPE

        assert widget is not None
        window.toggle_dock(True, MainUIWidgetType.BPM_INFO)
        qapp.processEvents()
        assert set(window.docks) == {"bpm_info"}
        assert window.bpm_info_widget is widget

    def test_add_unknown_type_creates_config_entry(self, window, qapp):
        """Добавление типа без записи в конфиге создаёт её (зона right)."""
        window.toggle_dock(True, MainUIWidgetType.WAVEFORM_INFO)
        qapp.processEvents()
        assert set(window.docks) == {"bpm_info", "waveform_info"}
        assert window.waveform_info_widget is not None
        assert window.config is not None
        assert window.config.docks is not None
        types = [w.type for w in window.config.docks.widgets]
        assert MainUIWidgetType.WAVEFORM_INFO in types
        area = next(
            w.area
            for w in window.config.docks.widgets
            if w.type == MainUIWidgetType.WAVEFORM_INFO
        )
        assert area.value == "right"

    def test_add_existing_type_is_noop(self, window):
        """Повторное добавление существующей панели ничего не меняет."""
        before = dict(window.docks)
        window.toggle_dock(True, MainUIWidgetType.BPM_INFO)
        assert window.docks == before

    def test_state_delivery_after_toggle(self, window, qapp):
        """После remove+re-add проброс состояний в панель работает."""
        from fractions import Fraction

        from app.lib.dto.component.beats_stream.beat import Beat
        from app.lib.dto.component.beats_stream.pattern_accent import (
            PatternAccent,
        )
        from app.lib.dto.component.beats_stream.pattern_part import (
            PatternPart,
        )

        window.toggle_dock(False, MainUIWidgetType.BPM_INFO)
        window.toggle_dock(True, MainUIWidgetType.BPM_INFO)
        qapp.processEvents()
        window.on_bpm_updated(99.5)
        bpm_widget = window.bpm_info_widget
        assert bpm_widget is not None
        assert bpm_widget.bpm_display.text.text() == "99.5"

        beat = Beat(
            pattern_id="p1",
            pattern_name="p1",
            pattern_part=PatternPart(value=Fraction(0)),
            pattern_accent=PatternAccent(value=Fraction(0)),
        )
        window.toggle_dock(True, MainUIWidgetType.BEAT_INFO)
        qapp.processEvents()
        window.on_beat(beat)
        beat_widget = window.beat_info_widget
        assert beat_widget is not None
        assert beat_widget._pattern_name_display.text.text() == "p1"

    def test_restart_persistence(self, window, qapp):
        """Изменённый набор панелей переживает перезапуск через dock_state.

        Контракт: состав панелей = docks.widgets (обновляется toggle_dock),
        dock_state хранит расположение. При рестарте передаются ОБА
        согласованными (как их записывает closeEvent).
        """
        window.toggle_dock(True, MainUIWidgetType.WAVEFORM_INFO)
        window.toggle_dock(False, MainUIWidgetType.BPM_INFO)
        qapp.processEvents()
        window.close()
        assert window.config is not None
        assert window.config.docks is not None
        saved = window.config.docks.dock_state
        assert saved is not None

        window2 = _load_window(
            {
                "docks": {
                    "widgets": [{"type": "waveform_info", "area": "right"}],
                    "dock_state": saved,
                }
            }
        )
        window2.show()
        qapp.processEvents()
        assert set(window2.docks) == {"waveform_info"}
        window2.deleteLater()
