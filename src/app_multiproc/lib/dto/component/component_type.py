from enum import StrEnum, auto


class ComponentType(StrEnum):
    CORE = auto()
    SLIDES_SOURCE_FOLDER = auto()
    BEATS_STREAM_TIMELINE = auto()
    SLIDES_STREAM_RANDOM = auto()
    UI_MAIN = auto()
    MONITOR_LOGGER = auto()
