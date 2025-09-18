import logging
from multiprocessing import Queue as SQ
from queue import Queue as LQ
from typing import Iterator, Union

from .message import Message

Queue = Union[LQ, SQ]

logger = logging.getLogger(__name__)


class GetMessage:
    def __init__(self, queues: list[Queue]):
        self.queues = queues

    def __await__(self):
        while True:
            for queue in self.queues:
                if queue.empty():
                    continue
                else:
                    return queue.get()
            yield
