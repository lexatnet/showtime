import logging
from typing import TYPE_CHECKING, Any, Iterator, Type

from app.lib.component.base.component import BaseComponent
from app.lib.component.registry import REGISTRY
from app.lib.dto.component import ComponentConfig

if TYPE_CHECKING:
    from .host import Host

logger = logging.getLogger(__name__)


class Components:
    # аннотация строкой: Host импортируется только для TYPE_CHECKING,
    # на python 3.13 (wine-сборка) нестроковая аннотация даёт NameError
    def __init__(self, host: "Host", config: list[ComponentConfig]) -> None:
        self.host = host
        self._components: dict[str, BaseComponent[Any]] = {}
        for component_config in config:
            component = self.create_component(component_config)
            self._components[component.name] = component

    def create_component(self, component_config: ComponentConfig) -> BaseComponent[Any]:
        klass: Type[BaseComponent[Any]] = REGISTRY[
            component_config.type
        ].component_class()
        logger.info("component config %s.", component_config)
        component = klass(parent=self.host, component_config=component_config)
        # ui_main: проброс пути и Config-объекта для записи dock-раскладки;
        # проверка duck-typing'ом (hasattr), не по типу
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
        logger.info("component %s created.", component_config.name)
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
