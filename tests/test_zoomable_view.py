"""Тесты ZoomableView: зум колесом, ограничение диапазона, вписывание сцены."""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPoint, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QWheelEvent

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QGraphicsScene

from app.lib.component.ui.config_editor.zoomable_view import (
    MAX_SCALE,
    MIN_SCALE,
    ZoomableView,
)


def _view(qapp) -> ZoomableView:
    scene = QGraphicsScene()
    scene.addRect(0, 0, 400, 300)
    view = ZoomableView(scene)
    view._test_scene = scene  # держим ссылку: PySide6 не владеет сценой
    view.resize(800, 600)
    view.show()  # viewport получает реальный размер для fitInView
    qapp.processEvents()
    return view


def _wheel_event(delta_y: int) -> QWheelEvent:
    # Порядок/состав аргументов QWheelEvent в PySide6 6.x: позиция,
    # глобальная позиция, pixelDelta, angleDelta, buttons, keyboard
    # modifiers, phase, source, inverted, device.
    event = QWheelEvent(
        QPoint(100, 100),
        QPoint(100, 100),
        QPoint(0, 0),
        QPoint(0, delta_y),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    return event


def test_wheel_zooms_in(qapp):
    view = _view(qapp)
    before = view.transform().m11()
    view.wheelEvent(_wheel_event(120))
    assert view.transform().m11() > before


def test_wheel_zooms_out(qapp):
    view = _view(qapp)
    before = view.transform().m11()
    view.wheelEvent(_wheel_event(-120))
    assert view.transform().m11() < before


def test_zoom_limits(qapp):
    view = _view(qapp)
    # раздуть до предела
    for _ in range(60):
        view.scale_by(1.2)
    assert view.transform().m11() <= MAX_SCALE + 1e-9
    # ужать до предела
    for _ in range(80):
        view.scale_by(0.8)
    assert view.transform().m11() >= MIN_SCALE - 1e-9


def test_fit_shows_whole_scene(qapp):
    view = _view(qapp)
    view.scale_by(3.0)  # сначала увеличиваем, затем вписываем
    view.fit()
    # видимая область покрывает весь bounding rect сцены
    visible = view.mapToScene(view.viewport().rect()).boundingRect()
    scene = view._test_scene
    assert visible.contains(scene.itemsBoundingRect())
