"""LRU-кеш декодированных слайдов с асинхронной загрузкой.

Декодирование изображения — самая дорогая операция на показе слайда
(десятки-сотни мс на тяжёлых файлах). ``SlidePixmapCache``:

- кеширует QPixmap по пути слайда (LRU, лимит по суммарной памяти);
- при промахе декодирует QImage в worker'е пула (QImage допустимо
  создавать вне GUI-потока), QPixmap создаётся уже в GUI-потоке при
  доставке результата (queued-сигнал);
- пре-декод соседних слайдов плейлиста в фоне (prepare), чтобы
  переключение не ждало диск;
- размытый фон под размер дисплея (``fit_blur_*``) считается в том же
  worker'е и живёт отдельным кешем по (путь, размер области, радиус): на
  показе остаётся только превратить QImage в QPixmap.

Устаревшие ответы дропаются: если пока грузился слайд A, запросили
слайд B — колбэк A не вызывается (generation counter, как в
slides_source/folder).
"""

import logging
from collections import OrderedDict
from typing import Callable

from PySide6.QtCore import QObject, QSize, Signal  # pylint: disable=no-name-in-module
from PySide6.QtGui import QImage, QPixmap  # pylint: disable=no-name-in-module

from app.lib.util.async_task import AsyncTask, default_pool
from app.lib.util.blur import blurred_background_image

logger = logging.getLogger(__name__)

#: Лимит кеша по суммарной памяти пиксельных данных, байт (~200 МБ)
DEFAULT_CACHE_LIMIT_BYTES = 200 * 1024 * 1024
#: Лимит кеша размытых фонов, байт: 27 МБ на запись в 5120x1354, поэтому
#: держим не больше нескольких текущих размеров области.
DEFAULT_BACKGROUND_LIMIT_BYTES = 128 * 1024 * 1024
#: Сколько соседних слайдов пре-декодировать вокруг текущего
NEIGHBOR_PRELOAD = 1


class SlidePixmapCache(QObject):
    """LRU-кеш QPixmap слайдов + асинхронная загрузка через пул потоков.

    Использование:

    - ``get(path, on_ready)``: мгновенно вернуть QPixmap из кеша либо
      начать загрузку; в первом случае возвращается QPixmap, во втором
      None, а ``on_ready(pixmap)`` вызовется в GUI-потоке, когда слайд
      готов (для устаревших запросов не вызывается вовсе);
    - ``prepare(paths)``: пре-декод в фоне (без колбэков);
    - ``clear()``: смена плейлиста — сброс кеша и генераций.
    """

    #: Слайд готов (успех или ошибка): путь + признак ошибки загрузки
    ready = Signal(str, bool)

    def __init__(
        self,
        limit_bytes: int = DEFAULT_CACHE_LIMIT_BYTES,
        background_limit_bytes: int = DEFAULT_BACKGROUND_LIMIT_BYTES,
    ) -> None:
        super().__init__()
        self._limit_bytes = limit_bytes
        self._cache: OrderedDict[str, QPixmap] = OrderedDict()
        self._used_bytes = 0
        self._background_limit_bytes = background_limit_bytes
        self._backgrounds: OrderedDict[tuple[str, int, int, float], QImage] = (
            OrderedDict()
        )
        self._background_bytes = 0
        # generation по каждому пути в загрузке; для дропа устаревших
        # ответов достаточно одного счётчика: актуален только последний
        # запрос
        self._generation = 0
        self._pending_path: str | None = None
        self._pending_callbacks: list[Callable[[QPixmap | None], None]] = []

    # ------------------------------------------------------------------
    # Публичный API
    # ------------------------------------------------------------------

    def get(
        self, path: str, on_ready: Callable[[QPixmap | None], None] | None = None
    ) -> QPixmap | None:
        """Пиксельная карта слайда: из кеша или начать загрузку.

        Args:
            path: Путь к файлу изображения.
            on_ready: Колбэк для случая промаха; вызывается в
                GUI-потоке с готовым pixmap (None при ошибке загрузки).
                Если до готовности пришёл новый запрос, для устаревшего
                колбэк не вызывается.

        Returns:
            QPixmap при попадании в кеш, иначе None (загрузка начата).
        """
        pixmap = self._cache_get(path)
        if pixmap is not None:
            return pixmap

        # новый запрос отменяет предыдущий незавершённый
        self._generation += 1
        self._pending_path = path
        self._pending_callbacks = [on_ready] if on_ready else []
        generation = self._generation

        task = AsyncTask(lambda: self._decode(path)).on_finished(
            lambda image: self._on_decoded(
                path=path, image=image, generation=generation
            )
        )
        task.run(pool=default_pool())
        return None

    def prepare(
        self,
        paths: list[str],
        on_ready: Callable[[str, bool], None] | None = None,
        background: tuple[QSize, float] | None = None,
    ) -> None:
        """Пре-декод слайдов в фоне (без отмены текущей загрузки).

        Args:
            paths: Пути слайдов для подготовки.
            on_ready: Необязательный колбэк ``(path, ok)`` в GUI-потоке, когда
                картинка стала доступна из кеша. Для уже закэшированных путей
                вызывается сразу (подготовка не нужна), для остальных — после
                фонового декода. Нужен, чтобы получатель мог сверить
                фактическое время подготовки с дедлайном показа.
            background: Необязательный ``(размер области, радиус)`` — вместе с
                декодом посчитать размытый фон для ``fit_blur_*``. Готовность
                фона тоже учитывается: если картинка в кеше есть, а фона нет,
                колбэк ждёт фон.
        """
        for path in paths:
            ready = self._cache_peek(path) is not None
            if ready and background is not None:
                ready = self.background(path, *background) is not None
            if ready:
                if on_ready is not None:
                    on_ready(path, True)
                continue
            logger.debug("Preload slide %s", path)
            self._preload_one(path, on_ready, background)

    def prepare_background(self, paths: list[str], size: QSize, radius: float) -> None:
        """Посчитать размытый фон заранее, не дожидаясь дедлайна показа.

        Размытие нужно к моменту показа, а стоит десятки мс; поэтому оно
        начинается сразу, как только стал известен кандидат (предсказание), а
        не за ``RENDER_LEAD_MS`` до срока, где воркеру остаётся 20 мс.

        Args:
            paths: Пути слайдов-кандидатов.
            size: Размер области дисплея, под который готовится фон.
            radius: Радиус размытия в пикселях дисплея.
        """
        if size.isEmpty() or not paths:
            return
        for path in paths:
            if self.background(path, size, radius) is not None:
                continue
            pixmap = self._cache_peek(path)
            source = pixmap.toImage() if pixmap is not None else None
            self._prepare_background_one(path, size, radius, source)

    def _prepare_background_one(
        self,
        path: str,
        size: QSize,
        radius: float,
        source: QImage | None,
    ) -> None:
        """Фоновый расчёт размытия; результат в кеш (GUI-поток)."""

        def compute() -> tuple[QImage | None, QImage | None]:
            image = source if source is not None else self._decode(path)
            if image is None or image.isNull():
                return None, None
            return image, blurred_background_image(image, size, radius)

        def on_computed(result: tuple[QImage | None, QImage | None]) -> None:
            image, background = result
            # декод кладём в основной кеш: отложенная подготовка к дедлайну
            # тогда не декодирует файл второй раз
            self._store(path=path, image=image)
            if background is not None and not background.isNull():
                self._store_background(path, size, radius, background)

        AsyncTask(compute).on_finished(on_computed).run(pool=default_pool())

    def background(self, path: str, size: QSize, radius: float) -> QImage | None:
        """Готовый размытый фон слайда под (размер области, радиус), если есть."""
        if size.isEmpty():
            return None
        key = (path, size.width(), size.height(), float(radius))
        background = self._backgrounds.get(key)
        if background is not None:
            self._backgrounds.move_to_end(key)
        return background

    def _preload_one(
        self,
        path: str,
        on_ready: Callable[[str, bool], None] | None = None,
        background: tuple[QSize, float] | None = None,
    ) -> None:
        """Фоновый декод одного слайда: результат в кеш (GUI-поток)."""

        def decode() -> tuple[QImage | None, QImage | None]:
            image = self._decode(path)
            blurred = None
            if image is not None and background is not None:
                blurred = blurred_background_image(image, background[0], background[1])
            return image, blurred

        def on_decoded(result: tuple[QImage | None, QImage | None]) -> None:
            image, blurred = result
            ok = image is not None and not image.isNull()
            self._store(path=path, image=image)
            if background is not None and blurred is not None and not blurred.isNull():
                self._store_background(path, background[0], background[1], blurred)
            if on_ready is not None:
                on_ready(path, ok)

        AsyncTask(decode).on_finished(on_decoded).run(pool=default_pool())

    def clear(self) -> None:
        """Сбросить кеш и отменить ожидание текущей загрузки (смена плейлиста)."""
        self._cache.clear()
        self._used_bytes = 0
        self._backgrounds.clear()
        self._background_bytes = 0
        self._generation += 1
        self._pending_path = None
        self._pending_callbacks = []

    # ------------------------------------------------------------------
    # Кеш
    # ------------------------------------------------------------------

    def _cache_peek(self, path: str) -> QPixmap | None:
        return self._cache.get(path)

    def _cache_get(self, path: str) -> QPixmap | None:
        """Взять из кеша с обновлением LRU-порядка."""
        pixmap = self._cache.get(path)
        if pixmap is not None:
            self._cache.move_to_end(path)
        return pixmap

    def _store(self, *, path: str, image: QImage | None) -> None:
        """Положить декодированное изображение в кеш (GUI-поток)."""
        if image is None or image.isNull():
            return
        pixmap = QPixmap.fromImage(image)
        if pixmap.isNull():
            logger.warning("Failed to convert QImage to QPixmap: %s", path)
            return
        old = self._cache.pop(path, None)
        if old is not None:
            self._used_bytes -= self._pixmap_bytes(old)
        self._cache[path] = pixmap
        self._used_bytes += self._pixmap_bytes(pixmap)
        self._evict()

    def _store_background(
        self, path: str, size: QSize, radius: float, background: QImage
    ) -> None:
        """Положить размытый фон в кеш и вытеснить лишнее (GUI-поток)."""
        key = (path, size.width(), size.height(), float(radius))
        old = self._backgrounds.pop(key, None)
        if old is not None:
            self._background_bytes -= self._image_bytes(old)
        self._backgrounds[key] = background
        self._background_bytes += self._image_bytes(background)
        while (
            self._background_bytes > self._background_limit_bytes
            and len(self._backgrounds) > 1
        ):
            _, evicted = self._backgrounds.popitem(last=False)
            self._background_bytes -= self._image_bytes(evicted)

    @staticmethod
    def _image_bytes(image: QImage) -> int:
        return image.sizeInBytes()

    @staticmethod
    def _pixmap_bytes(pixmap: QPixmap) -> int:
        return pixmap.width() * pixmap.height() * 4

    def _evict(self) -> None:
        """Вытеснить самые старые записи при превышении лимита памяти."""
        while self._used_bytes > self._limit_bytes and len(self._cache) > 1:
            _, pixmap = self._cache.popitem(last=False)
            self._used_bytes -= self._pixmap_bytes(pixmap)

    # ------------------------------------------------------------------
    # Загрузка
    # ------------------------------------------------------------------

    @staticmethod
    def _decode(path: str) -> QImage | None:
        """Декодировать файл в worker-потоке (QImage допустим вне GUI)."""
        image = QImage(path)
        if image.isNull():
            logger.warning("Cannot load slide image: %s", path)
            return None
        return image

    def _on_decoded(self, *, path: str, image: QImage | None, generation: int) -> None:
        """Результат worker'а в GUI-потоке: кеш + колбэки (если запрос актуален)."""
        self._store(path=path, image=image)
        if generation != self._generation or self._pending_path != path:
            # пока грузился, запросили другой слайд — колбэки устарели
            logger.debug("Slide load dropped: superseded (%s)", path)
            return
        callbacks = self._pending_callbacks
        self._pending_path = None
        self._pending_callbacks = []
        self.ready.emit(path, image is not None)
        for callback in callbacks:
            callback(self._cache_get(path))


__all__ = [
    "SlidePixmapCache",
    "DEFAULT_CACHE_LIMIT_BYTES",
    "DEFAULT_BACKGROUND_LIMIT_BYTES",
]
