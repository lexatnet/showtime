from .audio_stream.config import AudioStreamComponentConfig
from .beats_stream.timeline.config import TimelineBeatsStreamComponentConfig
from .core import CoreComponentConfig
from .metadata.json.config import JsonMetadataComponentConfig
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
    | JsonMetadataComponentConfig
    | AudioStreamComponentConfig
    | CoreComponentConfig
)
