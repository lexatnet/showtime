from .core import CoreComponentConfig
from .some import SomeComponentConfig

ComponentConfig = SomeComponentConfig | CoreComponentConfig
