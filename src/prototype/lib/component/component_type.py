from enum import StrEnum, auto

from lib.component_config import (
    CoreComponentConfig,
    SomeComponentConfig,
    ComponentConfig,
)

# from lib.messages.message_type import MessageType


class ComponentType(StrEnum):
    CORE = auto()
    SOME = auto()
    UI = auto()

    @property
    def config_type(self) -> ComponentConfig:
        _map: dict[ComponentType, ComponentConfig] = {
            ComponentType.CORE: CoreComponentConfig,
            ComponentType.SOME: SomeComponentConfig,
            ComponentType.UI: SomeComponentConfig,
        }
        return _map[self.value]

    # @property
    # def input_messages_types(self) -> list[MessageType]:
    #     _map: dict[ComponentType, MessageData] = {
    #         ComponentType.CORE: CreateComponentParams,
    #         ComponentType.SOME: RegisterComponentParams,
    #     }
    #     return _map[self.value]

    # @property
    # def output_messages_types(self) -> list[MessageType]:
    #     _map: dict[ComponentType, MessageData] = {
    #         ComponentType.CORE: CreateComponentParams,
    #         ComponentType.SOME: RegisterComponentParams,
    #     }
    #     return _map[self.value]
