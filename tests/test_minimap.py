"""Тесты Minimap: иконка в углу, раскрытие по наведению, драг двигает view."""

import gc

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QMouseEvent

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QGraphicsScene

from app.lib.component.ui.config_editor.zoomable_view import ZoomableView


@pytest.fixture
def minimap_view(qapp):
    """ZoomableView с большой сценой; аккуратный teardown против bus error.

    PySide6 при GC: сцена умирает -> QGraphicsView.setScene(None) ->
    update на уже частично разрушенном виджете (bus error при выходе из
    pytest). Удаляем view раньше сцены и разрываем связку со сценой.
    """
    scene = QGraphicsScene()
    scene.addRect(0, 0, 2000, 1200)  # сцена больше окна — есть куда прокручивать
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


def _mouse(view_or_widget, kind: str, x: float, y: float, on_view: bool = False):
    """kind: 'MousePress' | 'MouseMove' | 'MouseRelease'.

    on_view=False — событие на виджете миникарты (локальные координаты),
    on_view=True — на view (viewport-координаты), как в реальном GUI при
    активном grab.
    """
    target = view_or_widget
    handler = {
        "MousePress": "mousePressEvent",
        "MouseMove": "mouseMoveEvent",
        "MouseRelease": "mouseReleaseEvent",
    }[kind]
    event = QMouseEvent(
        {
            "MousePress": QMouseEvent.Type.MouseButtonPress,
            "MouseMove": QMouseEvent.Type.MouseMove,
            "MouseRelease": QMouseEvent.Type.MouseButtonRelease,
        }[kind],
        QPointF(x, y),
        QPointF(x, y),
        Qt.MouseButton.LeftButton if kind != "MouseMove" else Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    getattr(target, handler)(event)


def _center(view):
    return view.mapToScene(view.viewport().rect().center())


def _local_for(mm, view, scene_x, scene_y=600):
    """Точка сцены -> локальные координаты виджета миникарты.

    scene_to_minimap_pos уже возвращает локальные координаты виджета.
    """
    target = mm.scene_to_minimap_pos(QPointF(scene_x, scene_y))
    return target.x(), target.y()


def test_minimap_collapsed_by_default_and_expands_on_hover(minimap_view):
    view = minimap_view
    mm = view.minimap
    icon = mm.overlay_rect
    assert icon.width() < 100  # свёрнута в иконку
    assert mm.geometry().width() < 100

    # enter на виджет-иконку — раскрылась
    mm.enterEvent(None)
    assert mm.expanded
    assert mm.overlay_rect.width() > 200
    assert mm.geometry().width() > 200

    # курсор ушёл — свернулась
    mm.leaveEvent(None)
    assert not mm.expanded
    assert mm.overlay_rect == icon
    assert mm.geometry().width() < 100


def test_click_on_expanded_minimap_centers_view(minimap_view):
    view = minimap_view
    mm = view.minimap
    mm.enterEvent(None)  # наведение раскрывает
    assert mm.expanded

    # клик по точке правого нижнего угла сцены (локальные координаты виджета)
    local_x, local_y = _local_for(mm, view, 2000, 1200)
    _mouse(mm, "MousePress", local_x, local_y)
    # release в реальном GUI приходит на view (grab у viewport)
    _mouse(view, "MouseRelease", local_x + mm.x(), local_y + mm.y(), on_view=True)
    assert not mm.dragging, "dragging должен сброситься после release"
    assert view.viewport().mouseGrabber() is None, "grab должен быть снят"
    center = _center(view)
    # просмотр сместился к правому нижнему углу (заведомо правее/ниже центра)
    assert center.x() > 1000
    assert center.y() > 600


def test_drag_moves_view_and_unsticks(minimap_view):
    view = minimap_view
    mm = view.minimap
    mm.enterEvent(None)
    _mouse(mm, "MousePress", mm.width() / 2, mm.height() / 2)

    # серия движений с зажатой кнопкой: влево к началу сцены, затем вправо
    lx, ly = _local_for(mm, view, 0)
    _mouse(view, "MouseMove", lx + mm.x(), ly + mm.y(), on_view=True)
    x0 = _center(view).x()

    prev = x0
    for scene_x in (500, 1000, 1500, 2000):
        lx, ly = _local_for(mm, view, scene_x)
        _mouse(view, "MouseMove", lx + mm.x(), ly + mm.y(), on_view=True)
        x = _center(view).x()
        assert x > prev, f"move to {scene_x}: {x} <= {prev}"
        prev = x

    # release в реальном GUI приходит на view (grab у viewport)
    lx, ly = _local_for(mm, view, 2000)
    _mouse(view, "MouseRelease", lx + mm.x(), ly + mm.y(), on_view=True)
    assert not mm.dragging
    assert view.viewport().mouseGrabber() is None

    # после драга UI «не залипает»: клик по сцене не съедается драг-веткой
    # (проверяем, что dragging сброшен и hover-логика работает)
    _mouse(view, "MouseMove", 100, 100, on_view=True)
    assert not mm.expanded
