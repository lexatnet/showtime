from dataclasses import dataclass

from app.lib.dto.connection.config import ConnectionConfig

from .base import BaseComponentConfig
from .beats_stream.timeline.config import TimelineBeatsStreamComponentConfig
from .monitor.logger.config import LoggerMonitorComponentConfig
from .slides_source.folder.config import FolderSlidesSourceComponentConfig
from .slides_stream.base.config import BaseSlidesStreamComponentConfig
from .ui.main.config import MainUIComponentConfig


@dataclass
class CoreComponentConfig(BaseComponentConfig):
    components: list[
        TimelineBeatsStreamComponentConfig
        | FolderSlidesSourceComponentConfig
        | BaseSlidesStreamComponentConfig
        | MainUIComponentConfig
        | LoggerMonitorComponentConfig
    ]
    connections: list[ConnectionConfig]
