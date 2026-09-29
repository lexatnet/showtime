import logging
from typing import TYPE_CHECKING, Any, Iterator, Type

from app.lib.component.audio_stream import AudioStreamComponent
from app.lib.component.base.component import BaseComponent
from app.lib.component.beats_stream import TimelineBeatsStreamComponent
from app.lib.component.metadata import JsonMetadataComponent
from app.lib.component.monitor import LoggerMonitorComponent
from app.lib.component.slides_source import FolderSlidesSourceComponent
from app.lib.component.slides_stream import BaseSlidesStreamComponent
from app.lib.component.ui import MainUIComponent
from app.lib.dto.component import ComponentConfig
from app.lib.dto.component.component_type import ComponentType

if TYPE_CHECKING:
    from .host import Host

logger = logging.getLogger(__name__)

_map: dict[ComponentType, Type[BaseComponent[Any]]] = {
    ComponentType.BEATS_STREAM_TIMELINE: TimelineBeatsStreamComponent,
    ComponentType.AUDIO_STREAM: AudioStreamComponent,
    ComponentType.SLIDES_SOURCE_FOLDER: FolderSlidesSourceComponent,
    ComponentType.METADATA_JSON: JsonMetadataComponent,
    ComponentType.SLIDES_STREAM: BaseSlidesStreamComponent,
    ComponentType.MONITOR_LOGGER: LoggerMonitorComponent,
    ComponentType.UI_MAIN: MainUIComponent,
}


class Components:
    # аннотация строкой: Host импортируется только для TYPE_CHECKING,
    # на python 3.13 (wine-сборка) нестроковая аннотация даёт NameError
    def __init__(self, host: "Host", config: list[ComponentConfig]) -> None:
        self.host = host
        self._components: dict[str, BaseComponent[Any]] = {}
        for component_config in config:
            component = self.create_component(component_config)
            self._components[component.name] = component

    def create_component(self, config: ComponentConfig) -> BaseComponent[Any]:
        klass: Type[BaseComponent[Any]] = _map[config.type]
        logger.info("component config %s.", config)
        component = klass(parent=self.host, config=config)
        # ui_main: проброс пути и Config-объекта для записи dock-раскладки
        # (этап A5) — проверка duck-typing'ом (hasattr), не по типу
        if hasattr(component, "config_path"):
            # осознанная инъекция duck-typing'ом: config_path/_layout_save_config
            # живут не на всех компонентах, публичного API для этого нет
            component.config_path = self.host.config.config_file_path  # type: ignore[attr-defined]  # pylint: disable=protected-access
            component._layout_save_config = self.host.config  # type: ignore[attr-defined]  # pylint: disable=protected-access
            # окно уже создано в __init__ (ui_main_window.show()) — проброс
            # пути и в окно: контекстное меню/окно конфигурации читают файл
            window = getattr(component, "_ui_main_window", None)
            if window is not None:
                window.config_path = component.config_path
        logger.info("component %s created.", config.name)
        return component

    def __iter__(self) -> Iterator[BaseComponent[Any]]:
        return iter(self._components.values())

    def get_by_name(self, name: str) -> BaseComponent[Any]:
        return self._components[name]

    def __str__(self) -> str:
        return f"Components({self._components.values})"

    def __repr__(self) -> str:
        return str(self)


__all__ = [
    "Components",
]
