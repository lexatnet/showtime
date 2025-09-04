from dataclasses import dataclass
from lib.component_config import ComponentConfig
from lib.component.component_type import ComponentType


@dataclass
class CreateComponentData:
    type: ComponentType
    config: ComponentConfig

    def __post_init__(self):
        if not isinstance(self.config, self.type.config_type):
            raise ValueError(
                f"config of {self.type} should be instance of {self.type.config_type.__class__.__name__}"
            )
