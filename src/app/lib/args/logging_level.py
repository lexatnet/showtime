import logging
from enum import StrEnum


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


__all__ = ["LoggingLevel"]
