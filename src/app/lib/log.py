from contextlib import contextmanager
from enum import StrEnum
import logging
import sys


class LoggingLevel(StrEnum):
    ERROR = "error"
    INFO = "info"
    DEBUG = "debug"

    def to_logging_level(self):
        mapping = {
            "error": logging.ERROR,
            "info": logging.INFO,
            "debug": logging.DEBUG,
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
