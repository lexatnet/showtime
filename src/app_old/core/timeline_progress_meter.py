from app.beat.tick_receptor import TickReceptor
from app.components.beats_stream.timeline.timeline import Timeline
from app.core.signal_bus import SignalBus


class TimelineProgressMeter(TickReceptor):
    def __init__(self, timeline: Timeline, signal_bus: SignalBus):
        self._timeline = timeline
        self._signal_bus = signal_bus

    def recept_tick(self, tick):
        self._signal_bus.signal_beat_progress.emit(
            int(self._timeline.beat_progress * 100)
        )
        self._signal_bus.signal_pattern_progress.emit(
            int(self._timeline.pattern_progress * 100)
        )
