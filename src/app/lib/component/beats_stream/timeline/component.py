import uuid
from app.lib.channel.beats_stream_control import (
    BeatsStreamControlAction,
    BeatsStreamControlActionData,
    BeatsStreamControlStateData,
)
from app.lib.time_interval import TimeInterval
from app.lib.component.beats_stream.base import BaseBeatsStreamComponent
from app.lib.dto.component.beats_stream.timeline.status import Status

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QTimer
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)

from .pattern import Pattern
from .timeline import Timeline
from .beats_per_minute import BeatsPerMinute

TICKS_IN_BEAT = 10


def create_pattern(name: str, pattern_config: PatternConfig):
    structure = pattern_config.structure
    return Pattern(
        id=str(uuid.uuid1()),
        name=name,
        depth=len(set(structure)),
        length=len(structure),
        structure=structure,
    )


class TimelineBeatsStreamComponent(
    BaseBeatsStreamComponent[TimelineBeatsStreamComponentConfig]
):
    def __init__(self, /, parent=..., *, config=...):
        super().__init__(parent, config=config)
        self._timer = None
        self._bpm = None
        self._timeline = None
        self._status = Status.PAUSED

    @property
    def timer_interval(self) -> TimeInterval:
        return self.bpm.tick_delta

    @property
    def timer(self):
        if self._timer is None:
            timer = QTimer()
            timer.timeout.connect(self.tick)
            self._timer = timer
        return self._timer

    def tick(self):
        self.logger.debug("tick")
        beat = self.timeline.tick()
        if beat:
            self.logger.debug("beat")
            self.beats_stream_channel.signal_beat.emit(beat)

    def start(self):
        self.logger.info("start")
        self.timer.start(self.timer_interval.milliseconds)
        self.status = Status.STARTED

    def stop(self):
        self.logger.info("stop")
        self.timer.stop()
        self.status = Status.PAUSED

    @property
    def status(self) -> Status:
        return self._status

    @status.setter
    def status(self, status: Status):
        self._status = status
        self.beats_stream_control_channel.signal_status_updated.emit(status)

    @property
    def timeline(self):
        if self._timeline is None:
            flow = []

            for pattern_name in self.config.flow:
                flow.append(
                    create_pattern(pattern_name, self.config.patterns[pattern_name])
                )

            self._timeline = Timeline(flow=flow, bpm=self.bpm)
        return self._timeline

    @property
    def bpm(self):
        if self._bpm is None:
            self._bpm = BeatsPerMinute(
                value=self.config.bpm, ticks_in_beat=TICKS_IN_BEAT
            )
        return self._bpm

    def set_bpm(self, bpm: float):
        self.bpm.value = bpm
        return self.beats_stream_control_channel.signal_bpm_updated.emit(bpm)

    def on_signal_beats_stream_control_action(
        self, action: BeatsStreamControlActionData
    ):
        if action.action == BeatsStreamControlAction.START:
            self.start()
        elif action.action == BeatsStreamControlAction.STOP:
            self.stop()

    def on_signal_beats_stream_control_set_bpm(self, bpm):
        return self.set_bpm(bpm=bpm)

    def on_signal_beats_stream_control_get_state(self):
        return self.beats_stream_control_channel.emit(
            BeatsStreamControlStateData(status=self.status, bpm=self.bpm.value)
        )


__all__ = ["TimelineBeatsStreamComponent"]
