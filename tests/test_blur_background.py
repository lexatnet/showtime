"""Размытый фон: геометрия, эквивалентность, расчёт вне GUI-потока."""

import concurrent.futures
import time

import numpy as np
import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import (  # pylint: disable=no-name-in-module
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
)

from app.lib.component.ui.main.display import Display, render_blurred_background
from app.lib.util.blur import (
    BLUR_MAX_WIDTH,
    BLUR_MIN_WIDTH,
    blur_divisor,
    blurred_background_image,
)

#: Порог визуальной эквивалентности: средняя разница с эталоном
#: ``QGraphicsBlurEffect`` по яркости канала. Побитового совпадения быть не
#: может: box-каскад сохраняет энергию, а размытие Qt теряет её около 2 %
#: (замер: 4.0–4.3 из 255 на 1024–1280 px, 5.6 на 1280x720 при делителе 2).
#: На размытом фоне это уровень шума сжатия, поэтому порог — 8.
EQUIVALENT_MEAN_DIFF = 8.0


def _gradient_image(width: int = 1024, height: int = 576) -> QImage:
    """Диагональный градиент — картинка, на которой видна ошибка размытия."""
    image = QImage(width, height, QImage.Format.Format_RGB32)
    gradient = QLinearGradient(0, 0, width, height)
    gradient.setColorAt(0.0, QColor(20, 40, 90))
    gradient.setColorAt(0.4, QColor(180, 120, 40))
    gradient.setColorAt(0.7, QColor(40, 160, 90))
    gradient.setColorAt(1.0, QColor(230, 220, 200))
    painter = QPainter(image)
    painter.fillRect(image.rect(), gradient)
    painter.end()
    return image


def _as_array(image: QImage) -> np.ndarray:
    """RGBA premultiplied как массив (h, w, 4), int16 для разностей."""
    premultiplied = image.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
    buffer = premultiplied.constBits()
    data = np.frombuffer(
        buffer,
        dtype=np.uint8,
        count=premultiplied.height() * premultiplied.width() * 4,
    )
    return data.reshape(premultiplied.height(), premultiplied.width(), 4).astype(
        np.int16
    )


def _legacy_blurred(source: QImage, target: QSize, radius: float) -> QImage:
    """ЭТАЛОН: как фон считался до выноса в worker (QPixmap + эффект в сцене).

    Оставлен в тесте намеренно: это единственная копия прежнего алгоритма, и
    по ней проверяется, что новый расчёт не «улучшил» картинку до неузнаваемости.
    """
    # pylint: disable-next=import-outside-toplevel,no-name-in-module
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import (  # pylint: disable=import-outside-toplevel
        QGraphicsBlurEffect,
        QGraphicsPixmapItem,
        QGraphicsScene,
    )

    divisor = max(2, min(8, round(target.width() / BLUR_MIN_WIDTH)))
    small = QSize(target.width() // divisor, target.height() // divisor)
    cover = QPixmap.fromImage(source).scaled(
        small,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(cover)
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(radius / divisor)
    effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    item.setGraphicsEffect(effect)
    scene.addItem(item)
    scene.setSceneRect(0, 0, cover.width(), cover.height())
    image = QImage(cover.size(), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    scene.render(painter)
    painter.end()
    return image.scaled(
        target,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def _blur_display() -> Display:
    """Дисплей в режиме размытого фона (иначе фон вообще не готовится)."""
    # pylint: disable-next=import-outside-toplevel
    from app.lib.dto.component.ui.main.config import (
        MainUIDisplayConfig,
        MainUIDisplayScaleMode,
    )

    config = MainUIDisplayConfig(
        scale_mode=MainUIDisplayScaleMode.FIT_BLUR_BG, blur_radius=30.0
    )
    return Display(config)


def test_divisor_grows_with_target(qapp):
    """Копия уменьшается тем сильнее, чем больше область дисплея."""
    assert blur_divisor(QSize(800, 600)) == 2
    assert blur_divisor(QSize(1600, 900)) == 2
    assert blur_divisor(QSize(5120, 1354)) == 6
    assert blur_divisor(QSize(10000, 3000)) == 8


def test_background_has_target_size_and_transparent_edges(qapp):
    """Фон — ровно размер области дисплея, края прозрачные (затухание)."""
    source = _gradient_image(2048, 1152)
    target = QSize(1280, 720)
    background = blurred_background_image(source, target, 30.0)

    assert background.size() == target
    assert background.format() == QImage.Format.Format_ARGB32_Premultiplied
    pixels = _as_array(background)
    assert pixels[0, 0, 3] < 255, "угол должен быть полупрозрачным"
    assert pixels[target.height() // 2, target.width() // 2, 3] == 255


def test_constant_color_survives_blur(qapp):
    """Однотонный слайд остаётся ровно того же цвета (нет сдвига яркости)."""
    source = QImage(1024, 576, QImage.Format.Format_RGB32)
    source.fill(QColor(128, 64, 32))
    background = blurred_background_image(source, QSize(1024, 576), 30.0)
    pixels = _as_array(background)
    center = pixels[288, 512]
    assert list(center[:3]) == [128, 64, 32]
    assert center[3] == 255


def test_background_is_not_blocked(qapp):
    """Фон не растянут ближайшим соседом: нет видимых границ блоков.

    Легаси-альтернатива (``FastTransformation``) растягивает копию шириной
    ~850 px в 6 раз: на границе блока шаг между соседними столбцами доходит
    до 32–68 из 255, тогда как гладкий апскейл держится в единицах. Долю
    нулевых шагов мерить нельзя — размытие и на градиенте даёт повторяющиеся
    столбцы (90 % в обоих вариантах), поэтому критерий — максимальный шаг.
    """
    source = _gradient_image(5120, 1354)
    target = QSize(5120, 1332)
    background = blurred_background_image(source, target, 30.0)
    channel = _as_array(background)[:, :, 0].astype(np.int32)
    steps = np.abs(np.diff(channel, axis=1))
    assert steps.max() <= 16, f"шаг на границе {steps.max()}"


def test_blur_matches_legacy_effect(qapp):
    """Новый расчёт отличается от QGraphicsBlurEffect меньше порога."""
    source = _gradient_image(2048, 1152)
    for target in (QSize(1280, 720), QSize(1024, 512)):
        reference = _as_array(_legacy_blurred(source, target, 30.0))
        made = _as_array(blurred_background_image(source, target, 30.0))
        assert made.shape == reference.shape
        diff = np.abs(made[:, :, :3].astype(np.int32) - reference[:, :, :3])
        assert (
            diff.mean() < EQUIVALENT_MEAN_DIFF
        ), f"{target.width()}x{target.height()}: mean diff {diff.mean():.2f}"


def test_pixmap_wrapper_matches_image_api(qapp):
    """Путь промаха кеша (QPixmap) даёт тот же результат, что и QImage-путь."""
    # pylint: disable-next=no-name-in-module
    from PySide6.QtGui import QPixmap

    source = _gradient_image(1024, 576)
    target = QSize(800, 450)
    from_image = blurred_background_image(source, target, 20.0)
    from_pixmap = render_blurred_background(QPixmap.fromImage(source), target, 20.0)
    assert np.abs(_as_array(from_image) - _as_array(from_pixmap.toImage())).max() <= 1


def test_blur_runs_off_gui_thread(qapp):
    """Расчёт работает в worker'е пула: QPixmap и графическая сцена не нужны."""
    source = _gradient_image(2048, 1152)
    target = QSize(1600, 900)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        background = pool.submit(blurred_background_image, source, target, 30.0).result(
            timeout=30
        )
    assert not background.isNull()
    assert background.size() == target


def test_blur_cost_fits_worker_budget(qapp):
    """Один расчёт укладывается в бюджет подготовки (20 мс — только подсказка).

    Порог намеренно свободный: он ловит регресс «numpy начал считать
    секундами», а не колебания загрузки машины.
    """
    source = _gradient_image(5120, 1354)
    started = time.perf_counter()
    blurred_background_image(source, QSize(5120, 1332), 30.0)
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert elapsed_ms < 120, f"{elapsed_ms:.1f} мс"
    # геометрия копии не должна тихо помельчать: мелкий шаг даёт блочность
    assert BLUR_MAX_WIDTH == 1200
    assert blur_divisor(QSize(5120, 1332)) == 6


@pytest.mark.parametrize("size", [QSize(0, 0), QSize(1, 1)])
def test_degenerate_target_is_safe(qapp, size):
    """Нулевая область дисплея не роняет расчёт."""
    background = blurred_background_image(_gradient_image(64, 64), size, 10.0)
    assert background.isNull() or background.size() == size


@pytest.mark.parametrize(
    "mode",
    ["fit_blur_bg", "fit_blur_mirror_bg", "fit_blur_gradient_bg"],
)
def test_all_blur_modes_get_background(qapp, tmp_path, mode):
    """Все три режима с фоном его получают; режимы без фона — не получают."""
    # pylint: disable-next=import-outside-toplevel
    from app.lib.dto.component.slides_source.slide import Slide
    from app.lib.dto.component.ui.main.config import (
        MainUIDisplayConfig,
        MainUIDisplayScaleMode,
    )

    path = str(tmp_path / "slide.png")
    assert _gradient_image(1024, 576).save(path)
    display = Display(
        MainUIDisplayConfig(scale_mode=MainUIDisplayScaleMode(mode), blur_radius=30.0)
    )
    display.resize(640, 360)
    display.show()
    qapp.processEvents()

    display.display_slide(Slide(path=path))
    deadline = time.monotonic() + 10.0
    while (
        time.monotonic() < deadline and display._pixmap_item is None
    ):  # pylint: disable=protected-access
        qapp.processEvents()
        time.sleep(0.005)

    item = display._background_pixmap_item  # pylint: disable=protected-access
    assert item is not None
    assert not item.pixmap().isNull()


@pytest.mark.parametrize("mode", ["fit", "fill", "stretch", "fit_color_bg"])
def test_modes_without_background_skip_it(qapp, tmp_path, mode):
    """Без размытия фон не готовится и не считается (нет лишней работы)."""
    # pylint: disable-next=import-outside-toplevel
    from app.lib.dto.component.slides_source.slide import Slide
    from app.lib.dto.component.ui.main.config import (
        MainUIDisplayConfig,
        MainUIDisplayScaleMode,
    )

    path = str(tmp_path / "slide.png")
    assert _gradient_image(512, 288).save(path)
    display = Display(MainUIDisplayConfig(scale_mode=MainUIDisplayScaleMode(mode)))
    display.resize(320, 180)
    display.show()
    qapp.processEvents()

    display.prepare_slides([path], t_due_ns=time.monotonic_ns())
    assert display._background_spec() is None  # pylint: disable=protected-access

    display.display_slide(Slide(path=path))
    deadline = time.monotonic() + 10.0
    while (
        time.monotonic() < deadline and display._pixmap_item is None
    ):  # pylint: disable=protected-access
        qapp.processEvents()
        time.sleep(0.005)

    assert display.background_misses == 0
    assert display._background_pixmap_item is None  # pylint: disable=protected-access


def test_display_uses_prepared_background(qapp, tmp_path):
    """Дисплей берёт готовый фон из кеша и не считает его на показе."""
    from app.lib.dto.component.slides_source.slide import Slide

    path = str(tmp_path / "slide.png")
    assert _gradient_image(1024, 576).save(path)
    display = _blur_display()
    display.resize(640, 360)
    display.show()
    qapp.processEvents()

    display.prepare_slides([path], t_due_ns=time.monotonic_ns())
    deadline = time.monotonic() + 10.0
    viewport = display.view.viewport().size()
    while time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.005)
        if display._pixmap_cache.background(  # pylint: disable=protected-access
            path, viewport, 30.0
        ):
            break
    background_before = display.background_misses
    assert background_before == 0

    display.display_slide(Slide(path=path))
    qapp.processEvents()

    assert display.background_misses == background_before, "фон должен быть из кеша"
    item = display._background_pixmap_item  # pylint: disable=protected-access
    assert item is not None
    assert not item.pixmap().isNull()


def test_display_counts_background_miss(qapp, tmp_path):
    """Без подготовки фон считается на месте, и промах видно в счётчике."""
    from app.lib.dto.component.slides_source.slide import Slide

    path = str(tmp_path / "slide.png")
    assert _gradient_image(1024, 576).save(path)
    display = _blur_display()
    display.resize(640, 360)
    display.show()
    qapp.processEvents()

    display.display_slide(Slide(path=path))
    deadline = time.monotonic() + 10.0
    while (
        time.monotonic() < deadline and display._background_pixmap_item is None
    ):  # pylint: disable=protected-access
        qapp.processEvents()
        time.sleep(0.005)

    assert display.background_misses >= 1
    item = display._background_pixmap_item  # pylint: disable=protected-access
    assert item is not None
    assert not item.pixmap().isNull()
