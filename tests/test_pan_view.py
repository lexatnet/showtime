"""Тесты панорамирования ZoomableView: драг средней кнопкой и Alt+ЛКМ."""

import gc

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QMouseEvent

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QGraphicsScene

import pytest

from app.lib.component.ui.config_editor.zoomable_view import ZoomableView


@pytest.fixture
def pannable_view(qapp):
    """View с большой сценой; аккуратный teardown (см. test_minimap)."""
    scene = QGraphicsScene()
    scene.addRect(0, 0, 3000, 2000)
    view = ZoomableView(scene)
    view.resize(800, 600)
    view.show()
    qapp.processEvents()
    yield view
    view.setScene(None)
    view.deleteLater()
    qapp.processEvents()
    del view
    gc.collect()


def _mouse(view, kind: str, x: float, y: float, button, modifiers=Qt.KeyboardModifier.NoModifier):
    t = {
        "press": QMouseEvent.Type.MouseButtonPress,
        "move": QMouseEvent.Type.MouseMove,
        "release": QMouseEvent.Type.MouseButtonRelease,
    }[kind]
    event = QMouseEvent(
        t,
        QPointF(x, y),
        QPointF(x, y),
        button,
        button,
        modifiers,
    )
    handler = {
        "press": "mousePressEvent",
        "move": "mouseMoveEvent",
        "release": "mouseReleaseEvent",
    }[kind]
    getattr(view, handler)(event)


def _scroll(view):
    return (
        view.horizontalScrollBar().value(),
        view.verticalScrollBar().value(),
    )


def test_pan_with_middle_button(pannable_view):
    view = pannable_view
    before = _scroll(view)

    _mouse(view, "press", 400, 300, Qt.MouseButton.MiddleButton)
    _mouse(view, "move", 300, 250, Qt.MouseButton.MiddleButton)
    _mouse(view, "release", 300, 250, Qt.MouseButton.MiddleButton)

    after = _scroll(view)
    # сцена уезжает противоположно курсору: move влево => scroll вправо
    assert after[0] > before[0]
    assert after[1] > before[1]
    assert view._pan_last is None


def test_pan_with_alt_left_button(pannable_view):
    view = pannable_view
    before = _scroll(view)

    _mouse(
        view, "press", 400, 300, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.AltModifier,
    )
    _mouse(
        view, "move", 500, 400, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.AltModifier,
    )
    _mouse(view, "release", 500, 400, Qt.MouseButton.LeftButton)

    after = _scroll(view)
    # move вправо/вниз => сцена уезжает => scroll уменьшается
    assert after[0] < before[0]
    assert after[1] < before[1]


def test_left_button_without_alt_is_not_pan(pannable_view):
    """Обычный ЛКМ — rubber band, панорамирование не стартует."""
    view = pannable_view
    _mouse(view, "press", 400, 300, Qt.MouseButton.LeftButton)
    assert view._pan_last is None
    _mouse(view, "release", 420, 320, Qt.MouseButton.LeftButton)
