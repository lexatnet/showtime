"""SlidePixmapCache: LRU, асинхронная загрузка, дроп устаревшего."""

import time

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication, QSize
from PySide6.QtGui import QImage, QPixmap  # pylint: disable=no-name-in-module

from app.lib.util.slide_pixmap_cache import SlidePixmapCache


def _spin(timeout_s: float = 3.0) -> None:
    """Крутить event loop до завершения worker'ов в пуле."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.005)


def _make_png(tmp_path, name: str, width: int = 4, height: int = 4) -> str:
    """Создать PNG-файл; вернуть путь."""
    from PySide6.QtGui import QImage  # pylint: disable=import-outside-toplevel

    path = str(tmp_path / name)
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(0xFF00FF00)
    assert image.save(path), f"save failed: {path}"
    return path


def test_get_miss_then_ready(tmp_path, qapp):
    """Промах: загрузка начинается, результат доставляется колбэком."""
    path = _make_png(tmp_path, "a.png")
    cache = SlidePixmapCache()

    results: list[QPixmap | None] = []
    assert cache.get(path, on_ready=results.append) is None

    _spin()
    assert len(results) == 1
    assert isinstance(results[0], QPixmap)
    assert not results[0].isNull()

    # теперь из кеша — мгновенно
    cached = cache.get(path)
    assert isinstance(cached, QPixmap)


def test_get_error_returns_none_callback(tmp_path, qapp):
    """Несуществующий файл: колбэк с None, повторные запросы тоже None."""
    cache = SlidePixmapCache()
    results: list[QPixmap | None] = []
    assert cache.get(str(tmp_path / "nope.png"), on_ready=results.append) is None
    _spin()
    assert results == [None]


def test_lru_eviction(qapp):
    """Вытеснение старых записей при превышении лимита памяти.

    Чистая логика кеша, без асинхронных загрузок: порядок delivery
    worker'ов пула недетерминирован, поэтому кладём записи через
    _store() в контролируемом порядке (это тот же путь, что и после
    реальной загрузки).
    """
    # 4x4x4 = 64 байта на слайд; лимит — 2 слайда
    cache = SlidePixmapCache(limit_bytes=160)

    def image() -> QImage:
        img = QImage(4, 4, QImage.Format.Format_RGB32)
        img.fill(0xFF00FF00)
        assert not img.isNull()
        return img

    cache._store(path="p1", image=image())
    cache._store(path="p2", image=image())
    assert cache._cache_peek("p1") is not None
    cache._store(path="p3", image=image())

    # p1 вытеснен (LRU), p3 и p2 в кеше
    assert cache.get("p1") is None
    assert cache.get("p2") is not None
    assert cache.get("p3") is not None
    # get() обновил LRU-порядок: следующий store вытеснит p2, не p3
    cache._store(path="p4", image=image())
    assert cache.get("p2") is None
    assert cache.get("p3") is not None


def test_stale_request_dropped(tmp_path, qapp):
    """Пока грузится A, запросили B: колбэк A не вызывается."""
    cache = SlidePixmapCache()
    a_results: list[QPixmap | None] = []
    b_results: list[QPixmap | None] = []

    cache.get(_make_png(tmp_path, "a.png"), on_ready=a_results.append)
    cache.get(_make_png(tmp_path, "b.png"), on_ready=b_results.append)
    _spin()

    # устаревший колбэк не вызван вовсе (ни с pixmap, ни с None)
    assert a_results == []
    assert len(b_results) == 1


def test_clear_resets_cache_and_pending(tmp_path, qapp):
    """clear: кеш пуст, ожидание загрузки отменено."""
    path = _make_png(tmp_path, "a.png")
    cache = SlidePixmapCache()
    results: list[QPixmap | None] = []
    cache.get(path, on_ready=results.append)
    cache.clear()

    assert cache.get(path) is None
    _spin()
    # колбэк не вызван: запрос отменён clear'ом
    assert results == []


def test_background_prepared_and_cached_by_size(tmp_path, qapp):
    """prepare с фоном: размытие появляется в кеше под (путь, размер, радиус)."""
    path = _make_png(tmp_path, "a.png", width=64, height=32)
    cache = SlidePixmapCache()
    size = QSize(160, 90)

    cache.prepare([path], background=(size, 20.0))
    _spin()

    background = cache.background(path, size, 20.0)
    assert isinstance(background, QImage)
    assert background.size() == size
    # другой размер или радиус — другой ключ, готового фона нет
    assert cache.background(path, QSize(320, 180), 20.0) is None
    assert cache.background(path, size, 10.0) is None


def test_prepare_waits_for_background(tmp_path, qapp):
    """Картинка уже в кеше, фона нет — колбэк ждёт фон, а не зовётся сразу."""
    path = _make_png(tmp_path, "a.png", width=64, height=32)
    cache = SlidePixmapCache()
    cache.prepare([path])
    _spin()
    assert cache.get(path) is not None

    size = QSize(160, 90)
    ready: list[tuple[str, bool]] = []
    cache.prepare(
        [path], on_ready=lambda p, ok: ready.append((p, ok)), background=(size, 20.0)
    )
    _spin()

    assert ready == [(path, True)]
    assert cache.background(path, size, 20.0) is not None


def test_prepare_background_only(tmp_path, qapp):
    """prepare_background считает фон заранее, не трогая ожидание показа."""
    path = _make_png(tmp_path, "a.png", width=64, height=32)
    cache = SlidePixmapCache()
    size = QSize(160, 90)

    cache.prepare_background([path], size, 20.0)
    _spin()

    assert cache.background(path, size, 20.0) is not None
    assert cache.get(path) is not None, "декод тоже должен попасть в кеш"


def test_background_evicted_by_memory_limit(tmp_path, qapp):
    """Кеш фонов ограничен по памяти: старые записи вытесняются."""
    path = _make_png(tmp_path, "a.png", width=64, height=32)
    cache = SlidePixmapCache(background_limit_bytes=1)
    size = QSize(160, 90)

    cache._store_background(
        path, size, 20.0, QImage(size, QImage.Format.Format_ARGB32)
    )  # pylint: disable=protected-access
    assert cache.background(path, size, 20.0) is not None

    cache._store_background(  # pylint: disable=protected-access
        path, size, 30.0, QImage(size, QImage.Format.Format_ARGB32)
    )
    assert cache.background(path, size, 20.0) is None
    assert cache.background(path, size, 30.0) is not None


def test_clear_drops_backgrounds(tmp_path, qapp):
    """Смена плейлиста сбрасывает и фоны."""
    path = _make_png(tmp_path, "a.png", width=64, height=32)
    cache = SlidePixmapCache()
    size = QSize(160, 90)
    cache.prepare_background([path], size, 20.0)
    _spin()
    assert cache.background(path, size, 20.0) is not None

    cache.clear()
    assert cache.background(path, size, 20.0) is None


def test_prepare_populates_cache(tmp_path, qapp):
    """prepare: пре-декод без колбэков — потом get мгновенный."""
    cache = SlidePixmapCache()
    paths = [_make_png(tmp_path, f"{i}.png") for i in range(3)]

    cache.prepare(paths)
    _spin()

    for path in paths:
        assert isinstance(cache.get(path), QPixmap)
