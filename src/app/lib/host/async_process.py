import signal
import asyncio
import logging

from multiprocessing import Process, Queue

from lib.dto.message.message import Message
from lib.dto.message.message_type import MessageType
from lib.dto.message.get_message import GetMessage

logger = logging.getLogger(__name__)


Outputs = dict[str, Queue]


class AsyncProcess(Process):

    def __init__(self, *, name: str = ...):
        super().__init__(args=tuple(), kwargs=dict(), name=name)
        self.input = self.create_input_queue()
        self.outputs: Outputs = {}
        self.process = True
        self._events_loop = None

    @property
    def queues(self):
        return [self.input]

    def create_input_queue(self):
        return Queue()

    def set_outputs(self, outputs: Outputs):
        self.outputs = outputs

    async def process_message(self, message: Message) -> bool:
        logger.info("AsyncProcess %s process_message = %s", self.name, message)
        if message.type == MessageType.STOP_PROCESS:
            self.process = False
            return True
        return False

    @property
    def events_loop(self):
        if self._events_loop is None:

            async def process():
                self.process_ready()
                while self.process:
                    message = await GetMessage(self.queues)
                    await self.process_message(message)
                await self.exit()

            self._events_loop = process
        return self._events_loop()

    def process_ready(self):
        pass

    def run(self):
        logger.info("AsyncProcess %s run", self.name)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        asyncio.run(self.events_loop)

    async def exit(self):
        logger.info("AsyncProcess %s exit", self.name)
