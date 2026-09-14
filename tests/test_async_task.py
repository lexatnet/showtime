"""AsyncTask: выполнение в QThreadPool, доставка результата в главный поток."""

import time

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication, QThreadPool

from app.lib.util.async_task import AsyncTask


def _spin_events(timeout_s: float = 2.0) -> None:
    """Крутить event loop до получения результата (worker асинхронный)."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)


def test_async_task_delivers_result_in_main_thread(qapp):
    seen: list[int] = []
    task = AsyncTask[int](fn=lambda: 42).on_finished(seen.append)
    task.run(pool=QThreadPool.globalInstance())
    _spin_events()
    assert seen == [42]


def test_async_task_delivers_failure(qapp):
    failures: list[Exception] = []
    done: list[object] = []

    def boom() -> int:
        raise RuntimeError("boom")

    task = AsyncTask[int](boom)
    task.on_failed(failures.append).on_finished(done.append)
    task.run(pool=QThreadPool.globalInstance())
    _spin_events()
    assert len(failures) == 1
    assert str(failures[0]) == "boom"
    assert done == [None]


def test_async_task_works_with_global_pool(qapp):
    seen: list[str] = []
    AsyncTask[str](lambda: "ok").on_finished(seen.append).run()
    _spin_events()
    assert seen == ["ok"]
