from .beats_stream.timeline.config import TimelineBeatsStreamComponentConfig
from .core import CoreComponentConfig
from .monitor.logger.config import LoggerMonitorComponentConfig
from .slides_source.folder.config import FolderSlidesSourceComponentConfig
from .slides_stream.base.config import BaseSlidesStreamComponentConfig
from .ui.main.config import MainUIComponentConfig

ComponentConfig = (
    TimelineBeatsStreamComponentConfig
    | FolderSlidesSourceComponentConfig
    | BaseSlidesStreamComponentConfig
    | MainUIComponentConfig
    | LoggerMonitorComponentConfig
    | CoreComponentConfig
)
