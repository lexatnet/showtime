# import signal
import asyncio
import logging

from contextlib import contextmanager
from multiprocessing import cpu_count
import time

from lib.component.component_type import ComponentType
from lib.message import Message, MessageType
from lib.constants import CORE_COMPONENT_NAME, CORE_HOST_NAME
from lib.config.config import Config

from .host import Host

logger = logging.getLogger(__name__)


Hosts = dict[str, Host]


core_config = ComponentType.CORE.config_type(
    name=CORE_COMPONENT_NAME,
    components=[
        ComponentType.SOME.config_type(name=f"component-{index}", some=f"some-{index}")
        for index in range(2)
    ],
)


class Core(Host):
    def __init__(self, config: Config = ...):
        super().__init__(name=CORE_HOST_NAME)
        self._config = config
        self._hosts = None
        self._cpu_count = None

    @property
    def hosts(self) -> Hosts:
        if self._hosts is None:
            self._hosts = {}
            if self.cpu_count > 1:
                for i in range(2):
                    name = f"host-{i}"
                    self._hosts[name] = Host(name=name)
        return self._hosts

    @property
    def cpu_count(self) -> int:
        if self._cpu_count is None:
            self._cpu_count = cpu_count()
        return self._cpu_count

    @contextmanager
    def interruptable(self):
        try:
            yield
        except KeyboardInterrupt:
            logger.info("Ctrl-C detected. Initiating graceful shutdown...")
            self.send_stop_to_hosts()
        except Exception as e:
            logger.exception("An unexpected error occurred: %s", e)
        finally:
            self.send_stop_to_hosts()
            for host in self.hosts.values():
                host.join()
            logger.info("Program terminated gracefully.")

    def create_core_component(self):
        logger.debug("create_core_component")
        self.create_component(
            message=Message(
                target=CORE_HOST_NAME,
                type=MessageType.CREATE_COMPONENT,
                data=MessageType.CREATE_COMPONENT.data(
                    type=ComponentType.CORE, config=core_config
                ),
            )
        )

    def run_hosts(self):
        logger.info("core run_hosts")
        core_outputs = {host.name: host.input for host in self.hosts.values()}
        self.set_outputs(outputs=core_outputs)

        for host in self.hosts.values():
            host.set_outputs(
                outputs={
                    CORE_HOST_NAME: self.input,
                    **{
                        other_host.name: other_host.input
                        for other_host in self.hosts.values()
                        if other_host.name != host.name
                    },
                }
            )
            host.register_external_component(
                name=CORE_COMPONENT_NAME, host=CORE_HOST_NAME
            )
            host.start()

            while not host.is_alive():
                time.sleep(1)
                logger.info("core run_hosts waiting for host %s", host.name)

    def run(self):
        logger.info("core run")
        with self.interruptable():
            self.run_hosts()
            self.create_core_component()
            asyncio.run(self.events_loop)

    # TODO: delete test
    def send_some_messages(self):
        logger.info("core %s exit", self.name)
        for index in range(2):
            self.send_message(
                Message(
                    target=f"component-{index}",
                    type=MessageType.REDIRECT,
                    data=f"Message data {index}",
                )
            )

    def send_stop_to_hosts(self):
        logger.info("core %s exit", self.name)
        for host in self.hosts.values():
            self.send_message(
                Message(
                    target=host.name,
                    type=MessageType.STOP_PROCESS,
                    data=MessageType.STOP_PROCESS.data(message="int"),
                )
            )

    async def exit(self):
        logger.info("core %s exit", self.name)
