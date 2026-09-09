"""Логирование: уровень, настройка корневого логгера и отложенные вызовы."""

import logging
import sys
from contextlib import contextmanager
from enum import StrEnum
from functools import partial

from typing import Callable, Generic, TypeVar

T = TypeVar("T")


class LoggingLevel(StrEnum):
    """Текстовые уровни логирования для CLI (--log)."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    DEBUG = "debug"

    def to_logging_level(self) -> int:
        """Преобразовать элемент enum в константу модуля logging."""
        mapping = {
            "error": logging.ERROR,
            "info": logging.INFO,
            "debug": logging.DEBUG,
            "warning": logging.WARNING,
        }
        return mapping[self.value]


def setup_logger(level=logging.ERROR) -> None:
    """Настроить корневой логгер: формат, поток вывода и уровень."""
    logging.basicConfig(
        format="%(asctime)s:%(levelname)s:%(name)s:%(message)s",
        stream=sys.stdout,
        level=level,
    )


@contextmanager
def logging_section(logger, level="debug", label="Секция логирования", params=None):
    """Обрамить блок кода сообщениями «начало/конец» в логе.

    Args:
        logger: логгер, в который пишутся метки секции.
        level: имя метода логгера (по умолчанию ``debug``).
        label: понятное имя секции.
        params: дополнительные параметры секции (пишутся после «начало»).
    """
    func = getattr(logger, level)
    func(f"начало:{label}")
    if params:
        func(f"параметры:{params}")
    try:
        yield
    finally:
        func(f"конец:{label}")


class DefferedCallProxy(Generic[T]):
    """Прокси, накапливающий вызовы методов объекта и исполняющий их позже.

    Обращение к публичному методу обёрнутого объекта возвращает «пустую»
    функцию, которая лишь запоминает вызов (partial); при ``resolve_call``
    накопленные вызовы исполняются по порядку.
    """

    def __init__(self, instance: T) -> None:
        self._calls: list[partial[None]] = []
        self._instance = instance
        self._instance_methods = [
            method_name
            for method_name in dir(instance)
            if callable(getattr(instance, method_name))
            and not method_name.startswith("__")
        ]

    def __getattribute__(self, name):
        """Перехватить обращение к методу и вернуть накопитель вызова."""
        if name == "_instance_methods":
            return super().__getattribute__(name)
        if name in self._instance_methods:

            def wrapper(*args, **kwargs) -> None:
                call = partial(getattr(self._instance, name), *args, **kwargs)
                self._calls.append(call)

            return wrapper
        return super().__getattribute__(name)

    def resolve_call(self) -> None:
        """Исполнить все накопленные вызовы в порядке поступления."""
        for call in self._calls:
            call()


class DeferredLoggerAdapter(logging.LoggerAdapter):
    """Адаптер логгера, откладывающий вызовы методов логирования.

    Как и ``DefferedCallProxy``, запоминает вызовы методов
    (debug/info/warning/...) как partial и исполняет их при
    ``resolve_call`` — используется, когда сообщение нужно
    сформировать сейчас, а вывести после завершения блока.
    """

    def __init__(self, logger, extra=None) -> None:
        super().__init__(logger, extra)
        self._instance = logger
        self._calls: list[Callable[[], None]] = []
        self._deferred_methods_list = [
            "debug",
            "info",
            "warning",
            "warn",
            "error",
            "exception",
            "critical",
            "log",
        ]

    def __getattribute__(self, name):
        """Перехватить обращение к методу логирования и вернуть накопитель."""
        if name == "_deferred_methods_list":
            return super().__getattribute__(name)
        if name in self._deferred_methods_list:

            def wrapper(*args, **kwargs) -> None:
                call = partial(getattr(self._instance, name), *args, **kwargs)
                self._calls.append(call)

            return wrapper
        return super().__getattribute__(name)

    def resolve_call(self) -> None:
        """Исполнить все накопленные вызовы логирования."""
        for call in self._calls:
            call()


@contextmanager
def log_fin(logger):
    """Контекст: логгер-обёртка, чьи сообщения выводятся после выхода.

    Сообщения, отправленные через обёртку внутри блока, буферизуются и
    печатаются в ``finally`` — то есть после фактического завершения
    блока (в том числе при исключении).
    """
    fin_logger = DeferredLoggerAdapter(logger)
    try:
        yield fin_logger
    finally:
        fin_logger.resolve_call()
