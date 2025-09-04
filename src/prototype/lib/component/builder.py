import logging

from lib.message.data.create_component import CreateComponentData

from .component_type import ComponentType
from .base import BaseComponent, SendSignature
from .core import CoreComponent
from .some import SomeComponent
from .ui import UIComponent

logger = logging.getLogger(__name__)


_map: dict[ComponentType, BaseComponent] = {
    ComponentType.CORE: CoreComponent,
    ComponentType.SOME: SomeComponent,
    ComponentType.UI: UIComponent,
}


class Builder:

    def new_component(self, send_message: SendSignature, params: CreateComponentData):
        constructor: type[BaseComponent] = _map.get(params.type)
        if constructor:
            return constructor(
                name=params.config.name,
                send_message=send_message,
                config=params.config,
            )
