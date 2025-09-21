import logging

from lib.dto.message.data.create_component import CreateComponentData

from lib.dto.component.component_type import ComponentType
from .base import BaseComponent, SendSignature
from .core import CoreComponent
from .beats_stream import TimelineBeatsStreamComponent

# from .stub import StubComponent
from .monitor import LoggerMonitorComponent
from .slides_source import FolderSlidesSourceComponent
from .slides_stream import RandomSlidesStreamComponent
from .ui import MainUIComponent

logger = logging.getLogger(__name__)


_map: dict[ComponentType, BaseComponent] = {
    ComponentType.CORE: CoreComponent,
    ComponentType.BEATS_STREAM_TIMELINE: TimelineBeatsStreamComponent,
    ComponentType.SLIDES_SOURCE_FOLDER: FolderSlidesSourceComponent,
    ComponentType.SLIDES_STREAM_RANDOM: RandomSlidesStreamComponent,
    ComponentType.MONITOR_LOGGER: LoggerMonitorComponent,
    ComponentType.UI_MAIN: MainUIComponent,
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
