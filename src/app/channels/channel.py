from multiprocessing import Queue
from typing import Self

from .message_type import MessageType

from .output import Output
from .outputs import Outputs
from .input import Input
from .inputs import Inputs
from .channel_name import ChannelName
from .channel_type import ChannelType


class Channel:
    def __init__(
        self,
        *,
        connector_type: ChannelType = ...,
        name: ChannelName = ...,
        signals: list[Output] = ...,
        slots: list[Input] = ...,
    ):
        self._connector_type = connector_type
        self._name = name
        self._outputs = signals
        self._channel_outputs = None
        self._inputs = slots
        self._channel_inputs = None
        self._input_queue = None
        self._output_queue = None
        self._subscriptions = None

    @property
    def subscriptions(
        self,
    ) -> dict[MessageType, list[callable]]:
        if self._subscriptions is None:
            self._subscriptions = {}
        return self._subscriptions

    @property
    def outputs(
        self,
    ) -> Outputs:
        if self._channel_outputs is None:
            self._channel_outputs = Outputs(self._outputs)
        return self._channel_outputs

    @property
    def inputs(
        self,
    ) -> Inputs:
        if self._channel_inputs is None:
            self._channel_inputs = Inputs(self._inputs)
        return self._channel_inputs

    @property
    def type(self):
        return self._connector_type

    @property
    def name(self):
        return self._name

    @property
    def queue(
        self,
    ) -> Queue:
        if self._input_queue is None:
            self._input_queue = Queue()
        return self._input_queue

    def send(self, *, message_type: MessageType = ..., message: any):
        self._output_queue.put(message)

    def subscribe(self, *, message_type: MessageType = ..., handler: callable):
        if message_type in self.subscriptions:
            self.subscriptions[message_type].append(handler)
        else:
            self.subscriptions[message_type] = [handler]

    def dispatch(self, message_type: str, params: any):
        if message_type in self.subscriptions:
            for handler in self.subscriptions[message_type]:
                handler(params)

    def listen(self, *, message_type: MessageType = ..., handler: callable):
        pass

    def connect(self, *, channel: Self = ...):
        if channel == self:
            pass
        elif self.type == ChannelType.INPUT and channel.type == ChannelType.OUTPUT:
            pass
        elif self.type == ChannelType.OUTPUT and channel.type == ChannelType.INPUT:
            self._output_queue = channel.queue
        elif (
            self.type == ChannelType.INPUT_OUTPUT
            and channel.type == ChannelType.INPUT_OUTPUT
        ):
            self._output_queue = channel.queue
            channel.connect(self)

    def __str__(self):
        return f"Channel(type={self.type}, name={self.name}, outputs={self.outputs}, inputs={self.inputs})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Channel",
]
