from typing import Type
from lib.dto.component.component_type import ComponentType
from lib.dto.component import (
    CoreComponentConfig,
    FolderSlidesSourceComponentConfig,
    TimelineBeatsStreamComponentConfig,
    RandomSlidesStreamComponentConfig,
    MainUIComponentConfig,
    LoggerMonitorComponentConfig,
)


def get_component_config_class(component_type: ComponentType) -> Type:
    _map: dict[ComponentType, Type] = {
        ComponentType.CORE: CoreComponentConfig,
        ComponentType.SLIDES_SOURCE_FOLDER: FolderSlidesSourceComponentConfig,
        ComponentType.BEATS_STREAM_TIMELINE: TimelineBeatsStreamComponentConfig,
        ComponentType.SLIDES_STREAM_RANDOM: RandomSlidesStreamComponentConfig,
        ComponentType.UI_MAIN: MainUIComponentConfig,
        ComponentType.MONITOR_LOGGER: LoggerMonitorComponentConfig,
    }
    return _map[component_type]
