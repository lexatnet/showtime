"""AsyncTask: выполнение в QThreadPool, доставка результата в главный поток."""

import time

# pylint: disable-next=no-name-in-module
import shiboken6

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication, QThreadPool

from app.lib.util.async_task import AsyncTask, _Task, _TaskSignals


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


def test_task_result_dropped_when_signals_deleted(qapp):
    """Выход приложения: сигналы удалены раньше, чем worker дошёл до emit.

    Без защиты PySide печатает «Error calling Python override of
    QRunnable::run()» и трейсбек на каждый emit; результат в этот момент
    доставлять уже некуда.
    """
    signals = _TaskSignals()
    task = _Task(fn=lambda: 42, signals=signals)
    shiboken6.delete(signals)
    assert not shiboken6.isValid(signals)
    task.run()  # не бросает RuntimeError


def test_task_failure_dropped_when_signals_deleted(qapp):
    """Тот же путь для исключения из worker'а: два emit подряд, оба мертвы."""

    def boom() -> int:
        raise RuntimeError("boom")

    signals = _TaskSignals()
    task = _Task(fn=boom, signals=signals)
    shiboken6.delete(signals)
    task.run()  # не бросает RuntimeError


def test_task_emits_while_alive(qapp):
    """Контроль: с живыми сигналами путь эмиссии не изменился."""
    signals = _TaskSignals()
    seen: list[object] = []
    signals.done.connect(seen.append)
    _Task(fn=lambda: 7, signals=signals).run()
    assert seen == [7]
