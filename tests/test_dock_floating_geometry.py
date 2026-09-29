"""Тесты этапа G3: floating-геометрия док-панелей в dock_state (UC-W10).

Пробой показал: QMainWindow.saveState/restoreState сохраняет и размер,
и позицию плавающей панели целиком — отдельное хранение в docks не нужно.
"""

import base64

import pytest
from PySide6.QtCore import QRect

from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema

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
    """Окно с двумя dock-панелями."""
    w = _load_window(
        {
            "overlay": _OVERLAY,
            "docks": {
                "widgets": [
                    {"type": "bpm_info", "area": "left"},
                    {"type": "beat_info", "area": "right"},
                ]
            },
        }
    )
    w.show()
    qapp.processEvents()
    yield w
    w.deleteLater()


def test_floating_geometry_roundtrip(qapp, window):
    """UC-W10: размер и позиция плавающей панели переживают saveState→restore."""
    bpm = window._dock_factory.panels["bpm_info"]
    bpm.setFloating(True)
    bpm.setGeometry(QRect(137, 421, 250, 180))
    qapp.processEvents()

    state = window.collect_dock_state()
    assert state

    # отдельное окно — как перезапуск приложения
    second = _load_window(
        {
            "overlay": _OVERLAY,
            "docks": {
                "widgets": [
                    {"type": "bpm_info", "area": "left"},
                    {"type": "beat_info", "area": "right"},
                ]
            },
        }
    )
    try:
        second.show()
        qapp.processEvents()
        assert second.restoreState(base64.b64decode(state))
        qapp.processEvents()
        bpm2 = second._dock_factory.panels["bpm_info"]
        assert bpm2.isFloating()
        assert bpm2.geometry().size() == bpm.geometry().size()
        assert bpm2.geometry().topLeft() == bpm.geometry().topLeft()
    finally:
        second.deleteLater()
