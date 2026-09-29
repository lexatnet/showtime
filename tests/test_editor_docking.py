"""G1 (UC-W12): докинг в config_editor — features, tabify, плавание, roundtrip.

Аудит этапа G1: QDockWidget редактора имеют дефолтные features
(Closable|Movable|Floatable) и objectName (нужен для saveState/restoreState),
nesting включён. Тест фиксирует это поведение и roundtrip раскладки
(включая плавающую панель с геометрией) через saveState/restoreState.
"""

import base64
import json
import os

import pytest
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QDockWidget, QToolBar

from app.lib.component.ui.config_editor.editor_window import ConfigEditorWindow
from app.lib.component.ui.config_editor.model import EditorModel

EXAMPLE = os.path.join(
    os.path.dirname(__file__), "..", "showtime-config.example.json"
)


@pytest.fixture
def model(qapp) -> EditorModel:
    with open(EXAMPLE, encoding="utf-8") as f:
        return EditorModel.from_config_data(json.load(f))


@pytest.fixture
def docks_window(qapp, model):
    """Окно редактора с обеими док-панелями созданными."""
    window = ConfigEditorWindow(model)
    window.toggle_layout_panel()
    window.toggle_dock_panel()
    return window


def test_editor_docks_features(docks_window):
    """Панели редактора movable+floatable (features дефолтные/полные)."""
    for dock in (docks_window._layout_panel, docks_window._dock_panel):
        assert isinstance(dock, QDockWidget)
        features = dock.features()
        assert QDockWidget.DockWidgetFeature.DockWidgetMovable in features
        assert QDockWidget.DockWidgetFeature.DockWidgetFloatable in features
        assert QDockWidget.DockWidgetFeature.DockWidgetClosable in features


def test_editor_docks_object_names(docks_window):
    """objectName панелей и тулбара задан — иначе saveState их теряет."""
    assert docks_window._layout_panel.objectName()
    assert docks_window._dock_panel.objectName()
    for toolbar in docks_window.findChildren(QToolBar):
        assert toolbar.objectName(), "тулбар без objectName исключается из saveState"


def test_editor_dock_state_roundtrip(docks_window):
    """Раскладка (включая плавание и геометрию) переживает restoreState."""
    layout_panel = docks_window._layout_panel
    layout_panel.setFloating(True)
    layout_panel.setGeometry(120, 130, 320, 260)

    state = bytes(docks_window.saveState())
    restored = docks_window.restoreState(base64.b64decode(base64.b64encode(state)))

    assert restored
    assert layout_panel.isFloating()
    assert layout_panel.geometry().size() == QSize(320, 260)


def test_editor_docks_tabify(docks_window):
    """Две панели вкладываются друг в друга (dock-вкладки между панелями)."""
    layout_panel, dock_panel = docks_window._layout_panel, docks_window._dock_panel
    docks_window.tabifyDockWidget(layout_panel, dock_panel)
    tabified = docks_window.tabifiedDockWidgets(layout_panel)
    assert dock_panel in tabified
