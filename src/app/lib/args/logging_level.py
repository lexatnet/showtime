"""Текстовые уровни логирования для CLI и их преобразование."""

import logging
from enum import StrEnum


class LoggingLevel(StrEnum):
    """Текстовые уровни логирования (значения ``--log``)."""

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


__all__ = ["LoggingLevel"]
