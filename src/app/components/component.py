from abc import abstractmethod
from multiprocessing import Process
from typing import TypeVar, Generic

from app.channels.channels import Channels

C = TypeVar("ConfigType")


class Component(Process, Generic[C]):
    def __init__(self, *, name=..., config: C = ...):
        super().__init__()
        self._name = name
        self._config = config
        self._channels = None

    @property
    def name(self):
        return self._name()

    @property
    def channels(self):
        if self._channels is None:
            self._channels = self.create_channels()
        return self._channels

    @abstractmethod
    def create_channels(self) -> Channels:
        pass

    def __str__(self):
        return f"Component(name={self.name})"

    def __repr__(self):
        return str(self)

    def run(self):
        """Код, выполняемый в отдельном процессе."""


__all__ = [
    "Component",
]
