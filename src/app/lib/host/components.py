import logging
from typing import Any, Iterator
from app.lib.component.base.component import BaseComponent
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component import ComponentConfig

from app.lib.component.beats_stream import TimelineBeatsStreamComponent
from app.lib.component.slides_source import FolderSlidesSourceComponent
from app.lib.component.metadata import JsonMetadataComponent
from app.lib.component.slides_stream import RandomSlidesStreamComponent
from app.lib.component.monitor import LoggerMonitorComponent
from app.lib.component.ui import MainUIComponent

logger = logging.getLogger(__name__)

_map: dict[ComponentType, Any] = {
    ComponentType.BEATS_STREAM_TIMELINE: TimelineBeatsStreamComponent,
    ComponentType.SLIDES_SOURCE_FOLDER: FolderSlidesSourceComponent,
    ComponentType.METADATA_JSON: JsonMetadataComponent,
    ComponentType.SLIDES_STREAM_RANDOM: RandomSlidesStreamComponent,
    ComponentType.MONITOR_LOGGER: LoggerMonitorComponent,
    ComponentType.UI_MAIN: MainUIComponent,
}


class Components:
    def __init__(self, host=..., config: list[ComponentConfig] = ...):
        self.host = host
        self._components: dict[str, Any] = {}
        for component_config in config:
            component = self.create_component(component_config)
            self._components[component.name] = component

    def create_component(self, config: ComponentConfig):
        klass = _map[config.type]
        logger.info("component config %s.", config)
        component = klass(parent=self.host, config=config)
        logger.info("component %s created.", config.name)
        return component

    def __iter__(self) -> Iterator[BaseComponent]:
        return iter(self._components.values())

    def get_by_name(self, name: str):
        return self._components[name]

    def __str__(self):
        return f"Components({self._components.values})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Components",
]
