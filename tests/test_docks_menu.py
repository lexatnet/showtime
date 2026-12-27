"""Тесты этапа A4: меню «Панели» — добавить/убрать dock-панель на лету."""

import pytest

from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import (
    MainUIDockTabConfig,
    MainUIWidgetType,
)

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
    @staticmethod
    def _open_panels_menu(window):
        """Эмулировать открытие меню: aboutToShow пересобирает содержимое."""
        from PySide6.QtWidgets import QMenu

        menu = next(
            a for a in window.menuBar().actions() if a.text() == "&Panels"
        ).menu()
        assert isinstance(menu, QMenu)
        menu.aboutToShow.emit()
        return menu

    def test_menu_built(self, window):
        """Меню «Панели»: подменю панели с чекбоксом вкладки (A10)."""
        menu = self._open_panels_menu(window)
        sub = next(
            a for a in menu.actions() if a.objectName() == "docks_panel/bpm_info"
        ).menu()
        assert sub is not None
        bpm_action = next(
            a for a in sub.actions() if a.objectName() == "docks_menu/bpm_info"
        )
        assert bpm_action.isChecked()
        # ещё не размещённые типы — плоскими чекбоксами верхнего уровня
        beat = next(
            a for a in menu.actions() if a.objectName() == "docks_menu/beat_info"
        )
        assert not beat.isChecked()

    def test_menu_without_docks_section(self, qapp):
        """Конфиг без docks (pics-конфиг): меню строится, панели доступны.

        Раньше меню не строилось вовсе и панели нельзя было включить
        ниоткуда; теперь первое включение создаёт секцию лениво
        (детали — tests/test_docks_lazy_config.py).
        """
        window = _load_window({"overlay": _OVERLAY})
        menu = self._open_panels_menu(window)
        actions = [a for a in menu.actions() if a.isCheckable()]
        assert actions
        assert not any(a.isChecked() for a in actions)
        window.deleteLater()


class TestToggleDock:
    def test_remove_and_readd(self, window, qapp):
        """Убрать панель через toggle, вернуть, виджет переиспользуется."""
        widget = window._overlay_factory.widget_registry["bpm_info"]
        window.toggle_dock(False, MainUIWidgetType.BPM_INFO)
        qapp.processEvents()
        assert "bpm_info" not in window.docks
        assert window.bpm_info_widget is None
        # конфиг-запись убрана (панель с последней вкладкой удаляется)
        assert window.config is not None
        assert window.config.docks is not None
        assert window.config.docks.panels == []
        # виджет жив в реестре фабрики
        assert widget is not None
        window.toggle_dock(True, MainUIWidgetType.BPM_INFO)
        qapp.processEvents()
        assert set(window.docks) == {"bpm_info"}
        assert window.bpm_info_widget is widget

    def test_add_unknown_type_creates_config_entry(self, window, qapp):
        """Добавление типа без записи в конфиге создаёт панель (зона right)."""
        window.toggle_dock(True, MainUIWidgetType.WAVEFORM_INFO)
        qapp.processEvents()
        assert set(window.docks) == {"bpm_info", "waveform_info"}
        assert window.waveform_info_widget is not None
        assert window.config is not None
        assert window.config.docks is not None
        panel = next(
            p
            for p in window.config.docks.panels
            if any(MainUIWidgetType.WAVEFORM_INFO in g.widgets for g in p.tabs)
        )
        assert panel.area.value == "right"
        assert panel.id == "waveform_info"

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
            source="test-timeline",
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
