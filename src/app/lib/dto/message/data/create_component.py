from dataclasses import dataclass
import logging
from lib.dto.component import ComponentConfig
from lib.dto.component.component_type import ComponentType
from lib.component.get_component_config_class import get_component_config_class

logger = logging.getLogger(__name__)


@dataclass
class CreateComponentData:
    type: ComponentType
    config: ComponentConfig

    def __post_init__(self):
        component_config = get_component_config_class(self.type)
        logger.debug("component_config = %s", component_config)
        logger.debug("config = %s", self.config)
        if not isinstance(self.config, component_config):
            raise ValueError(
                f"config of {self.type} should be instance of {component_config.__class__.__name__}"
            )


__all__ = [
    "CreateComponentData",
]
