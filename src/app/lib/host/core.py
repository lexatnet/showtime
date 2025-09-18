import asyncio
import logging

from contextlib import contextmanager
from multiprocessing import cpu_count
import time

from lib.dto.message.data.register_component import RegisterComponentData
from lib.dto.message.data.stop_process import StopProcessData
from lib.dto.message.data.create_component import CreateComponentData
from lib.dto.component.component_type import ComponentType
from lib.component.get_component_config_class import get_component_config_class
from lib.dto.message import Message, MessageType
from lib.constants import CORE_COMPONENT_NAME, CORE_HOST_NAME
from lib.config.config import Config

from .host import Host


Hosts = dict[str, Host]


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

    @property
    def core_component_config(self) -> int:
        return get_component_config_class(ComponentType.CORE)(
            type=ComponentType.CORE,
            name=CORE_COMPONENT_NAME,
            components=self._config.components,
            connections=self._config.connections,
        )

    @contextmanager
    def interruptable(self):
        try:
            yield
        except KeyboardInterrupt:
            self.logger.info("Ctrl-C detected. Initiating graceful shutdown...")
        except Exception as e:
            self.logger.exception("An unexpected error occurred: %s", e)
        finally:
            self.send_stop_to_hosts()
            for host in self.hosts.values():
                host.join()
            asyncio.run(self.exit())
            self.logger.info("Program terminated gracefully.")

    def create_core_component(self):
        self.logger.debug("create_core_component")
        self.create_component(
            message=Message[CreateComponentData](
                target=CORE_HOST_NAME,
                type=MessageType.CREATE_COMPONENT,
                data=CreateComponentData(
                    type=ComponentType.CORE, config=self.core_component_config
                ),
            )
        )

    def register_component(self, message: Message[RegisterComponentData]) -> bool:
        if not super().register_component(message=message):
            return False

        return self.send_message(
            Message[RegisterComponentData](
                target=CORE_COMPONENT_NAME,
                type=MessageType.REGISTER_COMPONENT,
                data=message.data,
            )
        )

    def run_hosts(self):
        self.logger.info("core run_hosts")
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
                self.logger.info("core run_hosts waiting for host %s", host.name)

    def run(self):
        self.logger.info("core run")
        with self.interruptable():
            self.run_hosts()
            self.create_core_component()
            asyncio.run(self.events_loop)

    def send_stop_to_hosts(self) -> bool:
        self.logger.info("core %s exit", self.name)
        for host in self.hosts.values():
            sent = self.send_message(
                Message[StopProcessData](
                    target=host.name,
                    type=MessageType.STOP_PROCESS,
                    data=StopProcessData(message="int"),
                )
            )
            if not sent:
                return sent

    async def exit(self):
        self.logger.info("exit")
        await super().exit()
