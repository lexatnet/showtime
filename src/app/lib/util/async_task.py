"""Переиспользуемый перенос работы из UI-потока в пул потоков Qt.

Первый прецедент threading в проекте: результаты приходят в главный
поток через queued-сигнал (канал-архитектура не затрагивается).
"""

from typing import Callable, TypeVar

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

T = TypeVar("T")


class _TaskSignals(QObject):
    """Сигналы worker-задания (QObject, живущий в главном потоке)."""

    done = Signal(object)
    failed = Signal(object)  # Exception


class _Task(QRunnable):
    """Выполнить fn() в потоке пула; результат/ошибка — сигналом."""

    def __init__(self, fn: Callable[[], T], signals: _TaskSignals) -> None:
        super().__init__()
        self._fn = fn
        self._signals = signals

    def run(self) -> None:  # pylint: disable=invalid-name
        try:
            result = self._fn()
        except Exception as error:  # pylint: disable=broad-exception-caught
            self._signals.done.emit(None)
            self._signals.failed.emit(error)
            return
        self._signals.done.emit(result)


class AsyncTask[ResultT]:
    """Один вынос вызова в пул потоков с очередью результата в UI-поток.

    Использование: создать, подписаться на ``finished``, вызвать ``run``.
    Результат (или исключение) доставляется в главный поток через
    queued-соединение, независимо от того, где создан подписчик.
    """

    def __init__(self, fn: Callable[[], ResultT]) -> None:
        self._fn = fn
        self.signals = _TaskSignals()
        # pylint: disable-next=unnecessary-lambda
        self.signals.done.connect(lambda result: self._finish(result=result))
        self.signals.failed.connect(lambda error: self._fail(error=error))
        self._finished_callbacks: list[Callable[[ResultT], None]] = []
        self._failure_callbacks: list[Callable[[Exception], None]] = []

    def on_finished(self, callback: Callable[[ResultT], None]) -> "AsyncTask[ResultT]":
        """Подписаться на результат (вызывается в главном потоке)."""
        self._finished_callbacks.append(callback)
        return self

    def on_failed(self, callback: Callable[[Exception], None]) -> "AsyncTask[ResultT]":
        """Подписаться на ошибку worker'а."""
        self._failure_callbacks.append(callback)
        return self

    def run(self, pool: QThreadPool | None = None) -> None:
        # задержка в worker'е эмулируется вызывающим кодом; задача стартует
        # в пуле, результат приходит queued-сигналом в главный поток
        (pool or QThreadPool.globalInstance()).start(
            _Task(fn=self._fn, signals=self.signals)
        )

    def _finish(self, result) -> None:
        for callback in list(self._finished_callbacks):
            callback(result)

    def _fail(self, error) -> None:
        for callback in list(self._failure_callbacks):
            callback(error)


def default_pool() -> QThreadPool:
    return QThreadPool.globalInstance()


__all__ = ["AsyncTask", "default_pool"]
