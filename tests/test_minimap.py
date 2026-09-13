"""Тесты Minimap: иконка в углу, раскрытие по наведению, драг двигает view."""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QMouseEvent

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QGraphicsScene

from app.lib.component.ui.config_editor.zoomable_view import ZoomableView


def _setup(qapp):
    scene = QGraphicsScene()
    scene.addRect(0, 0, 2000, 1200)  # сцена больше окна — есть куда прокручивать
    view = ZoomableView(scene)
    view.resize(800, 600)
    view.show()
    qapp.processEvents()
    # держим ссылку на сцену — иначе PySide6 её соберёт
    view._scene_ref = scene  # type: ignore[attr-defined]
    return view


def _mouse(view, kind: str, x: float, y: float):
    """kind: 'MousePress' | 'MouseMove' | 'MouseRelease' на viewport-координатах."""
    event = QMouseEvent(
        {
            "MousePress": QMouseEvent.Type.MouseButtonPress,
            "MouseMove": QMouseEvent.Type.MouseMove,
            "MouseRelease": QMouseEvent.Type.MouseButtonRelease,
        }[kind],
        QPointF(x, y),
        QPointF(x, y),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    handler = {
        "MousePress": "mousePressEvent",
        "MouseMove": "mouseMoveEvent",
        "MouseRelease": "mouseReleaseEvent",
    }[kind]
    getattr(view, handler)(event)


def _center(view):
    return view.mapToScene(view.viewport().rect().center())


def test_minimap_collapsed_by_default_and_expands_on_hover(qapp):
    view = _setup(qapp)
    mm = view.minimap
    icon = mm.rect
    assert icon.width() < 100  # свёрнута в иконку

    # курсор над иконкой — раскрылась
    _mouse(view, "MouseMove", icon.center().x(), icon.center().y())
    assert mm.expanded
    assert mm.rect.width() > 200

    # курсор ушёл в сторону — свернулась
    _mouse(view, "MouseMove", 100, 100)
    assert not mm.expanded
    assert mm.rect == icon


def test_click_on_expanded_minimap_centers_view(qapp):
    view = _setup(qapp)
    mm = view.minimap
    # раскрыть наведением
    icon_center = mm.rect.center()
    _mouse(view, "MouseMove", icon_center.x(), icon_center.y())
    assert mm.expanded

    # точка правого нижнего угла сцены в viewport-координатах
    pos = mm.scene_to_minimap_pos(QPointF(2000, 1200))
    _mouse(view, "MousePress", pos.x(), pos.y())
    _mouse(view, "MouseRelease", pos.x(), pos.y())
    qapp.processEvents()
    center = _center(view)
    # просмотр сместился к правому нижнему углу (заведомо правее/ниже центра)
    assert center.x() > 1000
    assert center.y() > 600


def test_drag_moves_view(qapp):
    view = _setup(qapp)
    mm = view.minimap
    # раскрыть и начать драг
    icon_center = mm.rect.center()
    _mouse(view, "MouseMove", icon_center.x(), icon_center.y())
    _mouse(view, "MousePress", icon_center.x(), icon_center.y())

    # серия движений с зажатой кнопкой: влево к началу сцены, затем вправо
    start = mm.scene_to_minimap_pos(QPointF(0, 600))
    _mouse(view, "MouseMove", start.x(), start.y())
    qapp.processEvents()
    x0 = _center(view).x()

    prev = x0
    for scene_x in (500, 1000, 1500, 2000):
        pos = mm.scene_to_minimap_pos(QPointF(scene_x, 600))
        _mouse(view, "MouseMove", pos.x(), pos.y())
        qapp.processEvents()
        x = _center(view).x()
        assert x > prev, f"move to {scene_x}: {x} <= {prev}"
        prev = x

    end = mm.scene_to_minimap_pos(QPointF(2000, 600))
    _mouse(view, "MouseRelease", end.x(), end.y())
    qapp.processEvents()
    assert _center(view).x() > x0


def test_minimap_stays_in_corner_after_scroll(qapp):
    view = _setup(qapp)
    mm = view.minimap
    icon_before = mm.rect
    # сильный скролл через scrollbar — прежде (child-виджет) миникарту сдвигало
    view.horizontalScrollBar().setValue(1500)
    view.verticalScrollBar().setValue(900)
    qapp.processEvents()
    assert mm.rect == icon_before
    assert not mm.dragging
    # иконка осталась в углу, клик по ней работает
    center = mm.rect.center()
    _mouse(view, "MouseMove", center.x(), center.y())
    assert mm.expanded
    pos = mm.scene_to_minimap_pos(QPointF(0, 0))
    _mouse(view, "MousePress", pos.x(), pos.y())
    _mouse(view, "MouseRelease", pos.x(), pos.y())
    assert _center(view).x() < 1000
