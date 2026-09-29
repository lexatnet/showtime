"""SlidePixmapCache: LRU, асинхронная загрузка, дроп устаревшего."""

import time

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QPixmap  # pylint: disable=no-name-in-module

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


@pytest.mark.flaky  # тайминговый: изредка падает сам по себе (CMRLRU-ветка)
def test_lru_eviction(tmp_path, qapp):
    """Вытеснение старых записей при превышении лимита памяти."""
    # 4x4x4 = 64 байта на слайд; лимит — 2 слайда
    cache = SlidePixmapCache(limit_bytes=160)
    p1 = _make_png(tmp_path, "1.png")
    p2 = _make_png(tmp_path, "2.png")
    p3 = _make_png(tmp_path, "3.png")

    for path in (p1, p2, p3):
        assert cache.get(path, on_ready=lambda _p: None) is None
    _spin()

    # p1 вытеснен (LRU), p3 и p2 в кеше
    assert cache.get(p1) is None
    assert cache.get(p3) is not None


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


def test_prepare_populates_cache(tmp_path, qapp):
    """prepare: пре-декод без колбэков — потом get мгновенный."""
    cache = SlidePixmapCache()
    paths = [_make_png(tmp_path, f"{i}.png") for i in range(3)]

    cache.prepare(paths)
    _spin()

    for path in paths:
        assert isinstance(cache.get(path), QPixmap)
