import logging
import uuid

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QElapsedTimer, Qt, QTimer

from app.lib.channel.audio_clock import AudioClockChannel
from app.lib.channel.base import (
    ExceptionConnectTargetAsSource,
    ExceptionUnknownChannel,
)
from app.lib.channel.beats_stream_control import (
    BeatsStreamControlAction,
    BeatsStreamControlActionData,
    BeatsStreamControlStateData,
)
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlAction,
    BeatsStreamTimelineControlActionData,
    BeatsStreamTimelineControlChannel,
    BeatsStreamTimelineControlStateData,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.component.beats_stream.base import BaseBeatsStreamComponent
from app.lib.dto.component.audio_stream.beat_timing import BeatTiming
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.connection.protocol import Protocol
from app.lib.time_interval import TimeInterval

from .beats_per_minute import BeatsPerMinute
from .pattern import Pattern
from .tick_scheduler import TickScheduler
from .timeline import Timeline


def create_pattern(name: str, pattern_config: PatternConfig):
    structure = pattern_config.structure
    return Pattern(
        id=str(uuid.uuid1()),
        name=name,
        structure=structure,
    )


class TimelineBeatsStreamComponent(
    BaseBeatsStreamComponent[TimelineBeatsStreamComponentConfig]
):
    def __init__(self, /, parent=..., *, config=...) -> None:
        super().__init__(parent, config=config)
        self._beats_stream_timeline_control_channel: (
            BeatsStreamTimelineControlChannel | None
        ) = None
        self._audio_clock_channel: AudioClockChannel | None = None
        # последний измеренный бит аудио: пока только диагностика и данные
        # для фазовой петли (BeatClock) следующих этапов
        self._last_audio_beat: BeatTiming | None = None
        self._timer: QTimer | None = None
        self._bpm: BeatsPerMinute | None = None
        self._timeline: Timeline | None = None
        self._status = Status.PAUSED
        self._elapsed = QElapsedTimer()
        self._scheduler = TickScheduler(interval_ms=self.timer_interval.milliseconds)

    def connect_channel(self, role: ConnectionRole, channel) -> bool:
        if isinstance(channel, BeatsStreamTimelineControlChannel):
            self.connect_beats_stream_timeline_control_channel(
                channel=channel, role=role
            )
            return True
        if isinstance(channel, AudioClockChannel):
            self.connect_audio_clock_channel(channel=channel, role=role)
            return True
        if super().connect_channel(role, channel):
            return True
        raise ExceptionUnknownChannel(channel=channel)

    def connect_audio_clock_channel(
        self, role: ConnectionRole, channel: AudioClockChannel
    ) -> None:
        """Линк `audio_clock`: таймлайн только принимает измеренные биты."""
        if role == ConnectionRole.TARGET:
            self.logger.debug("connect_audio_clock_channel")
            channel.connect_target_channel(self.audio_clock_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    @property
    def audio_clock_channel(self) -> AudioClockChannel:
        """Канал измеренных битов аудио (Protocol.AUDIO_CLOCK): приёмник."""
        if self._audio_clock_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.AUDIO_CLOCK}"
            channel = AudioClockChannel(parent=self, objectName=channel_name)
            channel.signal_beat.connect(self.on_signal_audio_beat)
            self._audio_clock_channel = channel
        return self._audio_clock_channel

    @property
    def last_audio_beat(self) -> BeatTiming | None:
        """Последний измеренный бит аудио (None — сигнала ещё не было)."""
        return self._last_audio_beat

    def on_signal_audio_beat(self, timing: BeatTiming) -> None:
        """Измеренный бит аудио: запомнить. Темп НЕ применяется.

        Подстройка темпа и фазы — этапы 3–4 плана phase sync (`BeatClock` и
        эмиссия по сетке); до тех пор измерение только копится, чтобы
        поведение таймлайна не менялось.
        """
        self._last_audio_beat = timing
        if self.logger.isEnabledFor(logging.DEBUG):
            self.logger.debug(
                "audio beat: t_beat_ns=%d bpm=%.2f accent=%.2f",
                timing.t_beat_ns,
                timing.bpm,
                timing.accent,
            )

    def connect_beats_stream_timeline_control_channel(
        self, role: ConnectionRole, channel: BeatsStreamTimelineControlChannel
    ) -> None:
        if role == ConnectionRole.TARGET:
            self.logger.debug("connect_beats_stream_timeline_control_channel")
            channel.connect_target_channel(self.beats_stream_timeline_control_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    @property
    def beats_stream_timeline_control_channel(
        self,
    ) -> BeatsStreamTimelineControlChannel:
        if self._beats_stream_timeline_control_channel is None:
            channel_name = (
                f"{self.objectName()}/{Protocol.BEATS_STREAM_TIMELINE_CONTROL}"
            )
            channel = BeatsStreamTimelineControlChannel(
                parent=self, objectName=channel_name
            )
            channel.signal_action.connect(
                self.on_signal_beats_stream_timeline_control_action
            )
            channel.signal_get_state.connect(
                self.on_signal_beats_stream_timeline_control_get_state
            )
            self._beats_stream_timeline_control_channel = channel
        return self._beats_stream_timeline_control_channel

    def on_signal_beats_stream_timeline_control_action(
        self, action: BeatsStreamTimelineControlActionData
    ) -> None:

        self.logger.debug("on_signal_beats_stream_timeline_control_action")
        if action.action == BeatsStreamTimelineControlAction.RESET_BEAT:
            self.timeline.reset_beat_progress()
            # reset timer interval
            if self.status == Status.STARTED:
                self.start()
        elif action.action == BeatsStreamTimelineControlAction.NEXT_BEAT:
            self.timeline.set_next_beat_as_current()
        elif action.action == BeatsStreamTimelineControlAction.PREV_BEAT:
            self.timeline.set_prev_beat_as_current()
        elif action.action == BeatsStreamTimelineControlAction.RESET_PATTERN:
            self.timeline.reset_pattern_progress()
            # reset timer interval
            if self.status == Status.STARTED:
                self.start()
        elif action.action == BeatsStreamTimelineControlAction.NEXT_PATTERN:
            self.timeline.set_next_pattern_as_current()
            self.timeline.reset_beat_progress()
        elif action.action == BeatsStreamTimelineControlAction.PREV_PATTERN:
            self.timeline.set_prev_pattern_as_current()
            self.timeline.reset_beat_progress()
        else:
            self.logger.warning("Unknown timeline action: %s", action.action)

    def on_signal_beats_stream_timeline_control_get_state(self) -> None:
        self.logger.debug("on_signal_beats_stream_timeline_control_get_state")
        self.send(
            self.beats_stream_timeline_control_channel,
            self.beats_stream_timeline_control_channel.signal_state,
            BeatsStreamTimelineControlStateData(
                timeline=[
                    PatternConfig(name=name, structure=pattern.structure)
                    for name, pattern in zip(
                        self.config.flow, self.timeline.flow, strict=True
                    )
                ],
                current_pattern_index=self.timeline.current_pattern_index,
                current_pattern_beat_index=self.timeline.current_pattern_beat_index,
                status=self.status,
                bpm=self.bpm.value,
            ),
        )

    @property
    def timer_interval(self) -> TimeInterval:
        return self.bpm.tick_delta

    @property
    def timer(self) -> QTimer:
        if self._timer is None:
            timer = QTimer(self)
            # PreciseTimer: меньше джиттера самого таймера; дрейф всё равно
            # компенсирует TickScheduler — период битов считается от
            # монотонного времени, а не от числа срабатываний
            timer.setTimerType(Qt.TimerType.PreciseTimer)
            timer.timeout.connect(self.tick)
            self._timer = timer
        return self._timer

    def tick(self) -> None:
        # горячий путь: debug-гвард, чтобы не форматировать сообщение
        # и extra на каждый тик при выключенном DEBUG-уровне
        if self.logger.isEnabledFor(logging.DEBUG):
            self.logger.debug("tick")
        # сколько тиков «должно» произойти к текущему моменту: считаем от
        # монотонных миллисекунд с момента старта, а не от числа
        # срабатываний таймера — отставание (latency обработки) догоняется,
        # зазор больше интервала — ресинхронизация без лавины битов
        ticks = self._scheduler.advance(now_ms=self._elapsed.elapsed())
        for _ in range(ticks):
            beat = self.timeline.tick()
            if beat:
                if self.logger.isEnabledFor(logging.DEBUG):
                    self.logger.debug("beat")
                self.send(
                    self.beats_stream_channel,
                    self.beats_stream_channel.signal_beat,
                    beat,
                )

    def start(self) -> None:
        self.logger.info("start")
        # якорь времени заново: первый тик — немедленно (advance(0) == 1)
        self._elapsed.start()
        self._scheduler.reset(interval_ms=self.timer_interval.milliseconds)
        self.timer.start(self.timer_interval.milliseconds)
        self.status = Status.STARTED
        self.tick()

    def stop(self) -> None:
        self.logger.info("stop")
        self.timer.stop()
        self.status = Status.PAUSED

    @property
    def status(self) -> Status:
        return self._status

    @status.setter
    def status(self, status: Status):
        self._status = status
        self.send(
            self.beats_stream_control_channel,
            self.beats_stream_control_channel.signal_status_updated,
            status,
        )

    @property
    def timeline(self) -> Timeline:
        if self._timeline is None:
            flow: list[Pattern] = []

            for pattern_name in self.config.flow:
                flow.append(
                    create_pattern(pattern_name, self.config.patterns[pattern_name])
                )

            self._timeline = Timeline(flow=flow, bpm=self.bpm)
        return self._timeline

    @property
    def bpm(self) -> BeatsPerMinute:
        if self._bpm is None:
            self._bpm = BeatsPerMinute(
                value=self.config.bpm, ticks_in_beat=self.config.ticks_in_beat
            )
        return self._bpm

    def set_bpm(self, bpm: float):
        self.bpm.value = bpm
        # якорь времени заново: интервал сменился — прежняя сетка тиков
        # больше не имеет смысла, планируем от текущего момента
        self._elapsed.start()
        self._scheduler.reset(interval_ms=self.timer_interval.milliseconds)
        self.timer.setInterval(self.timer_interval.milliseconds)
        self.send(
            self.beats_stream_control_channel,
            self.beats_stream_control_channel.signal_bpm_updated,
            bpm,
        )

    def on_signal_beats_stream_control_action(
        self, action: BeatsStreamControlActionData
    ) -> None:
        if action.action == BeatsStreamControlAction.START:
            self.start()
        elif action.action == BeatsStreamControlAction.STOP:
            self.stop()

    def on_signal_beats_stream_control_set_bpm(self, bpm) -> None:
        self.logger.debug(f"on_signal_beats_stream_control_set_bpm {bpm}")
        # follow_bpm: если включён, этот вызов трактуется как внешняя
        # подстройка темпа (например, от audio_stream с измеренным BPM)
        # и ограничивается диапазоном bpm_min..bpm_max.
        if self.config.follow_bpm:
            clamped = max(self.config.bpm_min, min(bpm, self.config.bpm_max))
            if clamped != bpm:
                self.logger.debug(
                    "follow_bpm: %s out of range [%s..%s] — clamped to %s",
                    bpm,
                    self.config.bpm_min,
                    self.config.bpm_max,
                    clamped,
                )
            self.set_bpm(bpm=clamped)
        else:
            self.set_bpm(bpm=bpm)

    def on_signal_beats_stream_control_get_state(self) -> None:
        self.send(
            self.beats_stream_control_channel,
            self.beats_stream_control_channel.signal_state,
            BeatsStreamControlStateData(status=self.status, bpm=self.bpm.value),
        )


__all__ = ["TimelineBeatsStreamComponent"]
