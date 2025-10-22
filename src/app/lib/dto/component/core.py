from dataclasses import dataclass

from app.lib.dto.connection.config import ConnectionConfig

from .base import BaseComponentConfig

from .beats_stream.timeline.config import TimelineBeatsStreamComponentConfig
from .slides_source.folder.config import FolderSlidesSourceComponentConfig
from .slides_stream.random.config import RandomSlidesStreamComponentConfig
from .ui.main.config import MainUIComponentConfig
from .monitor.logger.config import LoggerMonitorComponentConfig


@dataclass
class CoreComponentConfig(BaseComponentConfig):
    components: list[
        TimelineBeatsStreamComponentConfig
        | FolderSlidesSourceComponentConfig
        | RandomSlidesStreamComponentConfig
        | MainUIComponentConfig
        | LoggerMonitorComponentConfig
    ]
    connections: list[ConnectionConfig]
