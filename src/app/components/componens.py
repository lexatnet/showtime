import logging
from app.config.components.component_config_data import (
    ComponentConfig,
    ComponentType,
)

from .component import Component
from .component_builder import ComponentBuilder
from .beats_stream.beats_stream_builder import BeatsStreamBuilder
from .slides_source.slides_source_builder import SlidesSourceBuilder
from .slides_stream.slides_stream_builder import SlidesStreamBuilder
from .monitor.monitor_builder import MonitorBuilder
from .ui.ui_builder import UIBuilder

logger = logging.getLogger(__name__)


class Components:
    def __init__(self, config: list[ComponentConfig]):
        self._components: dict[str, Component] = {}
        for component_config in config:
            component = self.create_component(component_config)
            self._components[component.name] = component

    def create_component(self, config: ComponentConfig) -> Component:
        _map: dict[ComponentType, ComponentBuilder] = {
            ComponentType.SLIDES_SOURCE: SlidesSourceBuilder,
            ComponentType.BEATS_STREAM: BeatsStreamBuilder,
            ComponentType.SLIDES_STREAM: SlidesStreamBuilder,
            ComponentType.MONITOR: MonitorBuilder,
            ComponentType.UI: UIBuilder,
        }
        builder = _map[config.type]()
        component = builder.create_component(
            parent=None, name=config.name, config=config.params
        )
        logger.info("component %s created.", config.name)
        return component

    def get_by_name(self, name: str):
        return self._components[name]

    def __str__(self):
        return f"Components({self._components.values})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Components",
]
