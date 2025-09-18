import logging
from threading import Timer

logger = logging.getLogger(__name__)


class IntervalTimer(Timer):

    def run(self):
        while not self.finished.is_set():
            self.finished.wait(self.interval)
            self.function(*self.args, **self.kwargs)


__all__ = [
    "IntervalTimer",
]
