import logging
import sys
from contextlib import contextmanager
from enum import StrEnum
from functools import partial


class LoggingLevel(StrEnum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    DEBUG = "debug"

    def to_logging_level(self):
        mapping = {
            "error": logging.ERROR,
            "info": logging.INFO,
            "debug": logging.DEBUG,
            "warning": logging.WARNING,
        }
        return mapping[self.value]


def setup_logger(level=logging.ERROR):
    logging.basicConfig(
        format="%(asctime)s:%(levelname)s:%(name)s:%(message)s",
        stream=sys.stdout,
        level=level,
    )


@contextmanager
def logging_section(logger, level="debug", label="Секция логирования", params=None):
    # Внутри вызова __enter__
    func = getattr(logger, level)
    func(f"начало:{label}")
    if params:
        func(f"параметры:{params}")
    try:
        yield
    finally:
        # Внутри вызова __exit__
        func(f"конец:{label}")


class DefferedCallProxy[T]:
    def __init__(self, instance: T) -> None:
        self._calls = []
        self._instance = instance
        self._instance_methods = [
            method_name
            for method_name in dir(instance)
            if callable(getattr(instance, method_name))
            and not method_name.startswith("__")
        ]

    def __getattribute__(self, name):
        if name == "_instance_methods":
            return super().__getattribute__(name)
        if name in self._instance_methods:

            def wrapper(*args, **kwargs):
                call = partial(getattr(self._instance, name), *args, **kwargs)
                self._calls.append(call)

            return wrapper
        return super().__getattribute__(name)

    def resolve_call(self):
        for call in self._calls:
            call()


class DeferredLoggerAdapter(logging.LoggerAdapter):
    def __init__(self, logger, extra=None) -> None:
        super().__init__(logger, extra)
        self._instance = logger
        self._calls = []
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
        if name == "_deferred_methods_list":
            return super().__getattribute__(name)
        if name in self._deferred_methods_list:

            def wrapper(*args, **kwargs):
                call = partial(getattr(self._instance, name), *args, **kwargs)
                self._calls.append(call)

            return wrapper
        return super().__getattribute__(name)

    def resolve_call(self) -> None:
        for call in self._calls:
            call()


@contextmanager
def log_fin(logger):

    fin_logger = DeferredLoggerAdapter(logger)
    try:
        yield fin_logger
    finally:
        fin_logger.resolve_call()
