import logging

from lib.dto.message.data.create_component import CreateComponentData

from lib.dto.component.component_type import ComponentType
from .base import BaseComponent, SendSignature
from .core import CoreComponent
from .beats_stream import TimelineBeatsStreamComponent
from .stub import StubComponent
from .monitor import LoggerMonitorComponent
from .ui import UIComponent

logger = logging.getLogger(__name__)


_map: dict[ComponentType, BaseComponent] = {
    ComponentType.CORE: CoreComponent,
    ComponentType.BEATS_STREAM_TIMELINE: TimelineBeatsStreamComponent,
    ComponentType.SLIDES_SOURCE_FOLDER: StubComponent,
    ComponentType.SLIDES_STREAM_RANDOM: StubComponent,
    ComponentType.MONITOR_LOGGER: LoggerMonitorComponent,
    ComponentType.UI_MAIN: UIComponent,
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
