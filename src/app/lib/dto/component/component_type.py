from enum import StrEnum, auto


class ComponentType(StrEnum):
    CORE = auto()
    SLIDES_SOURCE_FOLDER = auto()
    METADATA_JSON = auto()
    BEATS_STREAM_TIMELINE = auto()
    SLIDES_STREAM = auto()
    UI_MAIN = auto()
    MONITOR_LOGGER = auto()
    AUDIO_STREAM = auto()
