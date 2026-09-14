"""Offscreen Qt-тесты Display: стратегии масштабирования."""

# pylint: disable=protected-access

import time

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.component.ui.main.display import Display
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.ui.main.config import (
    MainUIDisplayConfig,
    MainUIDisplayScaleMode,
)

IMAGE_SIZE = (64, 48)  # пропорции 4:3


def _display_slide_sync(display: Display, slide: Slide) -> None:
    """Показ слайда с ожиданием асинхронного декода (промах кеша).

    Первый показ — декод в worker; крутит event loop до готовности.
    """
    display.display_slide(slide)
    if display._pixmap_item is not None:
        return
    deadline = time.monotonic() + 3.0
    while display._pixmap_item is None and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.005)


@pytest.fixture(name="slide")
def fixture_slide(tmp_path):
    """Создать реальный PNG-файл QImage и вернуть Slide на него."""
    # pylint: disable-next=no-name-in-module
    from PySide6.QtGui import QImage

    path = tmp_path / "sample.png"
    image = QImage(IMAGE_SIZE[0], IMAGE_SIZE[1], QImage.Format.Format_RGB32)
    image.fill(0xFF00FF00)
    assert image.save(str(path))
    return Slide(path=str(path))


def _display(mode: MainUIDisplayScaleMode, **kwargs) -> Display:
    return Display(MainUIDisplayConfig(scale_mode=mode, **kwargs))


class TestDisplayScaleModes:
    """Поведение сцены для каждой стратегии."""

    def test_fit_creates_single_item(self, qapp, slide):
        display = _display(MainUIDisplayScaleMode.FIT)
        _display_slide_sync(display, slide)
        assert display._pixmap_item is not None
        assert display._background_pixmap_item is None

    @pytest.mark.parametrize(
        "mode",
        [
            MainUIDisplayScaleMode.FIT_BLUR_BG,
            MainUIDisplayScaleMode.FIT_BLUR_MIRROR_BG,
            MainUIDisplayScaleMode.FIT_BLUR_GRADIENT_BG,
        ],
    )
    def test_blur_modes_have_background_item(self, qapp, slide, mode):
        display = _display(mode)
        _display_slide_sync(display, slide)
        assert display._background_pixmap_item is not None
        assert display._background_pixmap_item.graphicsEffect() is not None

    def test_original_size_no_scene_scaling(self, qapp, slide):
        display = _display(MainUIDisplayScaleMode.ORIGINAL_SIZE)
        _display_slide_sync(display, slide)
        rect = display.scene.sceneRect()
        pixmap = display._pixmap_item.pixmap()
        assert rect.width() == pixmap.width()
        assert rect.height() == pixmap.height()

    def test_stretch_fills_scene(self, qapp, slide):
        display = _display(MainUIDisplayScaleMode.STRETCH)
        _display_slide_sync(display, slide)
        display.resize(320, 240)
        pixmap = display._pixmap_item.pixmap()
        transform = display._pixmap_item.transform()
        scaled_w = transform.m11() * pixmap.width()
        scaled_h = transform.m22() * pixmap.height()
        rect = display.scene.sceneRect()
        assert scaled_w == pytest.approx(rect.width())
        assert scaled_h == pytest.approx(rect.height())

    def test_fill_covers_scene(self, qapp, slide):
        display = _display(MainUIDisplayScaleMode.FILL)
        _display_slide_sync(display, slide)
        display.resize(320, 240)
        rect = display.scene.sceneRect()
        item_rect = display._pixmap_item.mapRectToScene(
            display._pixmap_item.boundingRect()
        )
        assert item_rect.width() >= rect.width() - 1.0
        assert item_rect.height() >= rect.height() - 1.0

    def test_ken_burns_starts_timeline(self, qapp, slide):
        display = _display(MainUIDisplayScaleMode.KEN_BURNS)
        _display_slide_sync(display, slide)
        try:
            assert display._ken_burns_timeline is not None
            assert display._ken_burns_timeline.state().name == "Running"
        finally:
            display._stop_ken_burns()

    def test_set_display_config_relayouts(self, qapp, slide):
        display = _display(MainUIDisplayScaleMode.FIT)
        _display_slide_sync(display, slide)
        assert display._background_pixmap_item is None
        display.set_display_config(
            MainUIDisplayConfig(scale_mode=MainUIDisplayScaleMode.FILL)
        )
        assert display.scale_mode == MainUIDisplayScaleMode.FILL
