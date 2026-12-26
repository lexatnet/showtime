"""Размытие фона слайда под размер дисплея без QPixmap и QGraphicsScene.

Фон для ``fit_blur_*`` — уменьшенная копия слайда, размытая и растянутая по
покрытию. Считать её надо там же, где декодируется слайд, то есть в
worker'е пула потоков: на показе (в GUI-потоке) цена в 15–20 мс на 5120x1354
выбивает смену слайда из срока ``t_due``.

``QPixmap`` и ``QGraphicsBlurEffect`` в worker'е использовать нельзя: pixmap
требует GUI-поток, а эффект рисуется через pixmap внутри сцены. Поэтому
размытие здесь — сепарабельный box-blur (три прохода на ``numpy``) над
``QImage`` в premultiplied-представлении: та же геометрия (делитель, покрытие,
обрезка по центру, прозрачные края), но без графической сцены.

Визуально это не побитово то же самое, что ``QGraphicsBlurEffect``: ядро
box-каскада отличается от гауссова. Разница оценивается числом в тесте
``tests/test_blur_background.py`` (mean по каналам), а не «на глаз».
"""

import math

import numpy as np

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage  # pylint: disable=no-name-in-module

#: Ширина уменьшенной копии, около которой держится размытие: делитель растёт
#: вместе с областью дисплея, чтобы цена не зависела от разрешения.
BLUR_MIN_WIDTH = 800
#: Сколько box-проходов аппроксимируют гауссово размытие (стандартная схема:
#: три прохода дают ошибку в единицы процентов от настоящей гауссианы).
BOX_PASSES = 3
#: Радиус одного box-прохода от радиуса эффекта: подобрано сверкой с
#: ``QGraphicsBlurEffect`` (см. ``tests/test_blur_background.py``).
BOX_RADIUS_FACTOR = 0.6
#: Верхняя граница ширины копии, по которой считается box-каскад: на ``numpy``
#: цена растёт линейно с числом пикселей, а фон после размытия всё равно
#: растягивается до размера дисплея — мельче копия картинку не портит.
BLUR_MAX_WIDTH = 400


def blur_divisor(target: QSize) -> int:
    """Во сколько раз уменьшить копию перед размытием под этот размер."""
    return max(2, min(8, round(target.width() / BLUR_MIN_WIDTH)))


def blurred_background_image(source: QImage, target: QSize, radius: float) -> QImage:
    """Размытая копия слайда размером ``target`` (QImage, вне GUI-потока).

    Args:
        source: исходное изображение слайда (может быть 4K/5K).
        target: размер области дисплея, под который готовится фон.
        radius: радиус размытия в пикселях дисплея.

    Returns:
        Изображение размера ``target`` (ARGB32 premultiplied) либо пустое
        изображение, если исходник пуст или размер области нулевой.
    """
    if source.isNull() or target.isEmpty():
        return QImage()
    divisor = max(blur_divisor(target), math.ceil(target.width() / BLUR_MAX_WIDTH))
    small = QSize(
        max(1, target.width() // divisor),
        max(1, target.height() // divisor),
    )
    cover = source.scaled(
        small,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    blurred = _box_blur(cover, max(0.0, radius) / divisor)

    # обрезаем копию под пропорции дисплея ДО увеличения: иначе
    # KeepAspectRatioByExpanding растит втрое больше пикселей, чем нужно
    aspect = target.width() / max(1, target.height())
    width = blurred.width()
    height = blurred.height()
    if width / max(1, height) > aspect:
        width = max(1, round(height * aspect))
    else:
        height = max(1, round(width / aspect))
    left = max(0, (blurred.width() - width) // 2)
    top = max(0, (blurred.height() - height) // 2)
    cropped = blurred.copy(left, top, width, height)
    # растягивание — ближайшим соседом: копия уже размыта, разница с гладким
    # масштабированием остаётся в пределах единиц яркости (тест), а цена втрое
    # меньше (4 мс против 13–20 на 5120x1332)
    return cropped.scaled(
        target,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )


def _box_blur(image: QImage, radius: float) -> QImage:
    """Размыть изображение box-каскадом (три прохода, premultiplied ARGB)."""
    if radius < 0.5 or image.isNull():
        return image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    premultiplied = image.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
    width = premultiplied.width()
    height = premultiplied.height()
    buffer = premultiplied.constBits()
    if buffer is None:
        return premultiplied
    pixels = np.frombuffer(buffer, dtype=np.uint8, count=height * width * 4)
    planes = pixels.reshape(height, width, 4).astype(np.float32)

    step = max(1, round(radius * BOX_RADIUS_FACTOR))
    for _ in range(BOX_PASSES):
        planes = _box_axis(planes, step, 0)
        planes = _box_axis(planes, step, 1)

    result = np.clip(planes + 0.5, 0.0, 255.0).astype(np.uint8)
    blurred = QImage(
        result.data,
        width,
        height,
        width * 4,
        QImage.Format.Format_RGBA8888_Premultiplied,
    ).copy()
    return blurred.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def _box_axis(planes: np.ndarray, step: int, axis: int) -> np.ndarray:
    """Скользящее среднее с нулевым заполнением по одной оси (cumsum)."""
    window = 2 * step + 1
    pad = [(0, 0)] * planes.ndim
    pad[axis] = (step, step)
    padded = np.pad(planes, pad)
    cumulative = np.cumsum(padded, axis=axis, dtype=np.float32)
    zeros_shape = list(padded.shape)
    zeros_shape[axis] = 1
    cumulative = np.concatenate(
        [np.zeros(zeros_shape, dtype=np.float32), cumulative], axis=axis
    )
    length = planes.shape[axis]
    high = np.take(cumulative, np.arange(window, window + length), axis=axis)
    low = np.take(cumulative, np.arange(0, length), axis=axis)
    return (high - low) / window


__all__ = ["BLUR_MIN_WIDTH", "blur_divisor", "blurred_background_image"]
