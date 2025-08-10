from app.components.component_builder import ComponentBuilder
from app.config.components.beats_stream.params import BeatsStreamType
from .timeline.timeline_beats_stream import TimelineBeatsStream


class BeatsStreamBuilder(ComponentBuilder[BeatsStreamType]):

    def types_map(self):
        return {
            BeatsStreamType.TIMELINE: TimelineBeatsStream,
        }


__all__ = [
    "BeatsStreamBuilder",
]
