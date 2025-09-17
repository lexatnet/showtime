from app.components.component_builder import ComponentBuilder
from app.config.components.monitor.params import MonitorType
from .logger.logger import MonitorLogger


class MonitorBuilder(ComponentBuilder[MonitorType]):

    def types_map(self):
        return {
            MonitorType.LOGGER: MonitorLogger,
        }


__all__ = [
    "MonitorBuilder",
]
