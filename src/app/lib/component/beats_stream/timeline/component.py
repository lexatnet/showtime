import logging
import math
import time
import uuid

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QElapsedTimer, Qt, QTimer

from app.lib.audio.tempo_octave import (
    OctaveLatch,
    OctaveLatchConfig,
    band_limits,
    parse_octave_map,
)
from app.lib.channel.audio_clock import AudioClockChannel
from app.lib.channel.base import (
    ExceptionChannelNotReady,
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
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.phase_feedback import PhaseFeedbackData
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.connection.protocol import Protocol
from app.lib.time_interval import TimeInterval

from .beat_clock import NS_PER_MS, BeatClock, BeatClockConfig
from .beats_per_minute import BeatsPerMinute
from .pattern import Pattern
from .tick_scheduler import TickScheduler
from .timeline import Timeline

# опоздание эмиссии, после которого бит уже не «сразу по сетке» (ретро-догонов
# нет, бит выдаётся как есть) — порог только для диагностики
PHASE_LATE_MS = 20.0
# переслать измеренный BPM в UI только при заметном изменении, иначе надпись
# мигает на каждом бите
MEASURED_BPM_EPSILON = 0.05
# и не чаще раза в секунду: каждое обновление — перерисовка оверлея
MEASURED_BPM_PUSH_INTERVAL_S = 1.0
# порог заметности для UI и для пере-базирования темпа в tempo-режиме
BPM_PUSH_EPSILON = 0.3


def create_pattern(name: str, pattern_config: PatternConfig, source: str = ""):
    structure = pattern_config.structure
    return Pattern(
        id=str(uuid.uuid1()),
        name=name,
        structure=structure,
        source=source,
    )


class TimelineBeatsStreamComponent(
    BaseBeatsStreamComponent[TimelineBeatsStreamComponentConfig]
):
    def __init__(self, /, parent=..., *, component_config=..., app_config=...) -> None:
        super().__init__(
            parent, component_config=component_config, app_config=app_config
        )
        self._beats_stream_timeline_control_channel: (
            BeatsStreamTimelineControlChannel | None
        ) = None
        self._audio_clock_channel: AudioClockChannel | None = None
        # последний измеренный бит аудио: точка ре-лока и данные для фазовой
        # петли (BeatClock)
        self._last_audio_beat: BeatTiming | None = None
        # фазовая петля: период и расписание битов от измеренных битов аудио
        self._beat_clock: BeatClock | None = None
        # защёлка порядка темпа: ориентир задаёт ручной темп (тап), уровень
        # выбирается по устаканившемуся измерению и живёт до нового тапа
        self._latch: OctaveLatch | None = None
        self._timer: QTimer | None = None
        self._bpm: BeatsPerMinute | None = None
        self._timeline: Timeline | None = None
        self._status = Status.PAUSED
        self._elapsed = QElapsedTimer()
        self._scheduler = TickScheduler(interval_ms=self.timer_interval.milliseconds)
        # заданный темп: конфиг или последний ручной set_bpm (в phase —
        # «временное пере-базирование»); измеренный темп едет отдельно
        self._base_bpm: float | None = None
        # троттлинг сигнала измеренного BPM в UI
        self._last_measured_bpm: float | None = None
        self._last_measured_push_s: float = 0.0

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
        """Измеренный бит аудио: в phase-режиме — вход фазовой петли.

        В off/tempo измерение только копится (поведение таймлайна не
        меняется). В phase бит кормит `BeatClock`: клок правит период и фазу,
        а эмиссия идёт по его расписанию, а не по факту прихода измерения.
        """
        self._last_audio_beat = timing
        if self.phase_sync:
            self._feed_phase_clock(timing)
        elif self.audio_sync == "tempo":
            self._feed_tempo(timing)
        if self.logger.isEnabledFor(logging.DEBUG):
            self.logger.debug(
                "audio beat: t_beat_ns=%d bpm=%.2f accent=%.2f",
                timing.t_beat_ns,
                timing.bpm,
                timing.accent,
            )

    # --- режимы синхронизации с аудио ------------------------------------

    @property
    def audio_sync(self) -> str:
        """Режим синхронизации с аудио: off | tempo | phase.

        `follow_bpm` читается как `audio_sync="tempo"` (совместимость
        конфигов): явный `audio_sync` главнее.
        """
        mode = self.component_config.audio_sync
        if mode == "off" and self.component_config.follow_bpm:
            return "tempo"
        return mode

    @property
    def phase_sync(self) -> bool:
        """Биты эмитятся по сетке `BeatClock`, темп и фаза — измеренные."""
        return self.audio_sync == "phase"

    @property
    def beat_clock(self) -> BeatClock:
        """Фазовая петля таймлайна (создаётся при первом обращении)."""
        if self._beat_clock is None:
            clock = BeatClock(
                config=BeatClockConfig(
                    bpm_min=self.component_config.bpm_min,
                    bpm_max=self.component_config.bpm_max,
                ),
            )
            clock.reset(self.component_config.bpm)
            self._beat_clock = clock
        return self._beat_clock

    @property
    def _sync_offset_ns(self) -> int:
        """Визуальный трим: эмиссия раньше точки сетки."""
        return int(round(self.component_config.sync_offset_ms * NS_PER_MS))

    def _feed_phase_clock(self, timing: BeatTiming) -> None:
        """Скормить измеренный бит клоку и применить измеренный темп."""
        clock = self.beat_clock
        accepted = clock.feed(timing.t_beat_ns, timing.bpm, timing.accent)
        self._send_phase_feedback(timing)
        if not accepted:
            return
        self._feed_level_latch(timing)
        measured = clock.bpm
        if self.logger.isEnabledFor(logging.DEBUG):
            # сырой темп анализатора — в лог: в UI едет применённый
            # (защёлкнутый и зажатый полосой), иначе октава не видна
            self.logger.debug(
                "measured bpm raw %.2f, applied %.2f", timing.bpm, measured
            )
        if abs(measured - self.bpm.value) >= MEASURED_BPM_EPSILON:
            # В phase измерение главнее ручного темпа: значение BPM в
            # состоянии — измеренное, якорь сетки клок держит сам.
            self._apply_measured_bpm(measured)
        if self.status == Status.STARTED:
            self._schedule_next_beat()

    def _feed_level_latch(self, timing: BeatTiming) -> None:
        """Покормить защёлку порядка темпа; в момент защёлки — применить её.

        Окно устаканивания открывает ручной тап (``set_bpm``), поэтому без
        тапа в сессии защёлки нет и поведение петли прежнее.
        """
        latch = self._latch
        if latch is None or latch.latched:
            return
        latched = latch.feed(timing.t_beat_ns, timing.bpm)
        if latched is None:
            return
        # «tap level: detected ... x ... = ... (tap ...)» уже в логе защёлки;
        # клок переезжает на уровень одним шагом, фаза (якорь) не сдвигается
        self.beat_clock.set_latch(latched, self.component_config.tap_band)

    def _create_level_latch(self, reference_bpm: float) -> None:
        """Новый ориентир уровня: окно устаканивания начинается заново."""
        try:
            weights = parse_octave_map(self.component_config.tap_octave)
        except ValueError as error:
            # схема такое не пропускает; защита для правки конфига руками
            self.logger.warning("tap_octave ignored: %s", error)
            self._latch = None
            return
        self._latch = OctaveLatch(
            OctaveLatchConfig(
                reference_bpm=reference_bpm,
                weights=weights,
                band=self.component_config.tap_band,
                bpm_min=self.component_config.bpm_min,
                bpm_max=self.component_config.bpm_max,
            )
        )

    def _send_phase_feedback(self, timing: BeatTiming) -> None:
        """Телеметрия петли в UI: чем кончился этот измеренный бит.

        Вердикт читается у клока сразу после ``feed`` (клок — единственный
        владелец решения). Отправка необязательная: в конфиге без линка
        `beats_stream` timeline -> ui (или до конца линковки) вердикт просто
        никому не нужен, поведение таймлайна не меняется.
        """
        clock = self.beat_clock
        feedback = PhaseFeedbackData(
            t_ns=int(timing.t_beat_ns),
            error_ns=int(clock.last_error_ns or 0),
            verdict=clock.last_verdict,
            step_ns=clock.last_step_ns,
        )
        try:
            self.send(
                self.beats_stream_channel,
                self.beats_stream_channel.signal_phase_feedback,
                feedback,
            )
        except ExceptionChannelNotReady:
            pass

    def _apply_measured_bpm(self, bpm: float) -> None:
        """Записать BPM без перезапуска якоря (phase-режим).

        Применённое значение — состояние таймлайна; в UI измеренный темп
        уходит отдельным сигналом `signal_bpm_measured` с троттлингом
        (не чаще раза в секунду и только при изменении больше 0.3 BPM):
        иначе надпись мигает на каждом бите и добавляет перерисовку.
        """
        self.logger.debug("measured bpm %.2f (was %.2f)", bpm, self.bpm.value)
        self.bpm.value = bpm
        now_s = time.monotonic()
        if self._last_measured_bpm is not None:
            if abs(bpm - self._last_measured_bpm) <= BPM_PUSH_EPSILON:
                return
            if now_s - self._last_measured_push_s < MEASURED_BPM_PUSH_INTERVAL_S:
                return
        self._last_measured_bpm = bpm
        self._last_measured_push_s = now_s
        self.send(
            self.beats_stream_control_channel,
            self.beats_stream_control_channel.signal_bpm_measured,
            bpm,
        )

    def _feed_tempo(self, timing: BeatTiming) -> None:
        """tempo-режим: измеренный BPM применяется с клэмпом, фазы нет.

        Клэмп `bpm_min..bpm_max` — защита от мусорных детекций; порог
        заметности — чтобы не перезапускать якорь тик-цикла на каждом бите.
        После защёлки уровня тем же клэмпом работает полоса вокруг защёлки:
        внутри полосы темп живой, октавный скачок не проходит.
        """
        bpm = max(
            self.component_config.bpm_min,
            min(timing.bpm, self.component_config.bpm_max),
        )
        latch = self._latch
        if latch is not None:
            # feed сам логирует момент защёлки; окно копит сырой темп
            latch.feed(timing.t_beat_ns, timing.bpm)
            latched_bpm = latch.latched_bpm
            if latched_bpm is not None:
                low, high = band_limits(latched_bpm, self.component_config.tap_band)
                bpm = min(max(bpm, low), high)
        if abs(bpm - self.bpm.value) < BPM_PUSH_EPSILON:
            return
        self._apply_tempo_bpm(bpm)

    def _apply_tempo_bpm(self, bpm: float) -> None:
        """Применить темп в off/tempo, не пересоздавая защёлку уровня.

        Отдельно от ``set_bpm``: измеренный поток tempo-режима идёт этим
        путём, иначе каждый бит сбрасывал бы окно устаканивания.
        """
        # в tempo измеренный темп и есть заданный: база для UI следует за ним
        self._base_bpm = bpm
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

    # --- эмиссия по сетке клока ------------------------------------------

    def _attach_preview(self, beat: Beat) -> None:
        """Положить в бит данные следующего бита паттерна (если знаем).

        Таймлайн знает будущее: следующий бит — это текущий индекс паттерна
        (на границе — первый бит следующего паттерна). Потребители получают
        точное предсказание вместо набора кандидатов. Плановая точка
        следующего бита — ``next_ns`` текущего (в off/tempo её нет).
        """
        preview = self.timeline.preview_beat()
        if preview is None:
            return
        preview.t_ns = beat.next_ns
        beat.preview = preview

    def _schedule_next_beat(self) -> None:
        """Поставить single-shot таймер на следующую точку сетки (phase)."""
        clock = self.beat_clock
        now_ns = time.monotonic_ns()
        due_ns = clock.next_beat_ns() - self._sync_offset_ns
        period_ns = clock.period_ns
        self.timeline.set_clock_progress(
            0.0 if period_ns <= 0 else 1.0 - (due_ns - now_ns) / period_ns
        )
        # QTimer работает в целых миллисекундах: округляем вверх, чтобы бит не
        # уходил раньше точки сетки
        delay_ms = max(0, math.ceil((due_ns - now_ns) / NS_PER_MS))
        timer = self.timer
        timer.setSingleShot(True)
        timer.setInterval(delay_ms)
        timer.start()

    def emit_phase_beat(self) -> None:
        """Слот таймера в phase-режиме: бит по расписанию сетки.

        Опоздание не догоняется пачкой (ретро-догонов нет); если сетка ушла
        вперёд больше чем на полупериод, бит пропускается по политике
        просрочки `beats_stream`, а сетка продолжается. Пере-арм таймера — в
        `finally`: исключение в эмиссии не должно останавливать сетку.
        """
        if self.status != Status.STARTED:
            return
        clock = self.beat_clock
        now_ns = time.monotonic_ns()
        due_ns = clock.next_beat_ns() - self._sync_offset_ns
        try:
            late_ns = now_ns - due_ns
            if late_ns > clock.period_ns / 2:
                self.logger.warning(
                    "phase: beat skipped, late %.1f ms (period %.1f ms)",
                    late_ns / NS_PER_MS,
                    clock.period_ns / NS_PER_MS,
                )
            else:
                if late_ns > PHASE_LATE_MS * NS_PER_MS:
                    self.logger.debug(
                        "phase: late %.1f ms, emitted as is", late_ns / NS_PER_MS
                    )
                beat = self.timeline.advance_beat()
                beat.t_ns = due_ns
                # lookahead для потребителей: следующая точка той же сетки
                # (с тем же тримом) — под неё готовится переход слайда
                beat.next_ns = due_ns + int(round(clock.period_ns))
                self._attach_preview(beat)
                self.send(
                    self.beats_stream_channel,
                    self.beats_stream_channel.signal_beat,
                    beat,
                )
        finally:
            clock.on_beat_emitted(now_ns)
            self._schedule_next_beat()

    def _emit_phase_beat_now(self) -> None:
        """Немедленная эмиссия по ручной команде (NEXT_BEAT в phase)."""
        now_ns = time.monotonic_ns()
        beat = self.timeline.advance_beat()
        beat.t_ns = now_ns
        beat.next_ns = now_ns + int(round(self.beat_clock.period_ns))
        self._attach_preview(beat)
        self.send(
            self.beats_stream_channel,
            self.beats_stream_channel.signal_beat,
            beat,
        )
        # точка сетки отработана сейчас: расписание сдвигается на период,
        # сама сетка (фаза) не переставляется
        self.beat_clock.on_beat_emitted(now_ns)
        if self.status == Status.STARTED:
            self._schedule_next_beat()

    def _relock_phase_clock(self) -> None:
        """RESET_BEAT в phase: сетка — на ближайшем распознанном бите."""
        clock = self.beat_clock
        beat = self._last_audio_beat
        clock.reset(self.bpm.value)
        if beat is not None:
            clock.feed(beat.t_beat_ns, beat.bpm, beat.accent)
        if self.status == Status.STARTED:
            self._schedule_next_beat()

    def on_signal_phase_action(
        self, action: BeatsStreamTimelineControlActionData
    ) -> None:
        """Ручные NEXT/PREV/RESET_BEAT в phase-режиме.

        Сдвиг сетки на период бесполезен (она периодична), поэтому команды
        переопределены: NEXT_BEAT — выдать следующий бит паттерна сразу,
        PREV_BEAT — шаг паттерна назад, RESET_BEAT — ре-лок сетки к
        последнему распознанному биту и сброс прогресса.
        """
        if action.action == BeatsStreamTimelineControlAction.RESET_BEAT:
            self.timeline.reset_beat_progress()
            self._relock_phase_clock()
        elif action.action == BeatsStreamTimelineControlAction.NEXT_BEAT:
            self._emit_phase_beat_now()
        elif action.action == BeatsStreamTimelineControlAction.PREV_BEAT:
            self.timeline.step_beat_back()
        elif action.action == BeatsStreamTimelineControlAction.RESET_PATTERN:
            self.timeline.reset_pattern_progress()
            if self.status == Status.STARTED:
                self._schedule_next_beat()
        elif action.action == BeatsStreamTimelineControlAction.NEXT_PATTERN:
            self.timeline.set_next_pattern_as_current()
            self.timeline.reset_beat_progress()
        elif action.action == BeatsStreamTimelineControlAction.PREV_PATTERN:
            self.timeline.set_prev_pattern_as_current()
            self.timeline.reset_beat_progress()
        else:
            self.logger.warning("Unknown timeline action: %s", action.action)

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
        if self.phase_sync:
            self.on_signal_phase_action(action)
            return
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
                        self.component_config.flow, self.timeline.flow, strict=True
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
        """Слот таймера: тик-цикл (off/tempo) либо бит по сетке (phase)."""
        if self.phase_sync:
            self.emit_phase_beat()
            return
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
                self._attach_preview(beat)
                self.send(
                    self.beats_stream_channel,
                    self.beats_stream_channel.signal_beat,
                    beat,
                )

    def start(self) -> None:
        if self.phase_sync:
            self.logger.info("start (phase)")
            # якорь не перезапускается: сетка клока продолжает фазу, а точки,
            # прошедшие на паузе, `next_beat_ns` пропускает без догона пачкой
            self.status = Status.STARTED
            # базовый темп в UI: измеренный придёт отдельным сигналом
            self.send(
                self.beats_stream_control_channel,
                self.beats_stream_control_channel.signal_bpm_updated,
                self.base_bpm,
            )
            self._schedule_next_beat()
            return
        self.logger.info("start")
        # якорь времени заново: первый тик — немедленно (advance(0) == 1)
        self._elapsed.start()
        self._scheduler.reset(interval_ms=self.timer_interval.milliseconds)
        self.timer.setSingleShot(False)
        self.timer.start(self.timer_interval.milliseconds)
        self.status = Status.STARTED
        self.tick()

    def stop(self) -> None:
        self.logger.info("stop")
        self.timer.stop()
        self.status = Status.PAUSED

    def on_application_exit(self) -> None:
        """Остановить таймер сетки: приложение завершается."""
        self.stop()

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

            for pattern_name in self.component_config.flow:
                flow.append(
                    create_pattern(
                        pattern_name,
                        self.component_config.patterns[pattern_name],
                        source=self.name,
                    )
                )

            self._timeline = Timeline(flow=flow, bpm=self.bpm)
        return self._timeline

    @property
    def bpm(self) -> BeatsPerMinute:
        if self._bpm is None:
            self._bpm = BeatsPerMinute(
                value=self.component_config.bpm,
                ticks_in_beat=self.component_config.ticks_in_beat,
            )
        return self._bpm

    @property
    def base_bpm(self) -> float:
        """Заданный темп: из конфига либо последний ручной `set_bpm`.

        В phase измеренный темп живёт отдельно (`beat_clock.bpm`) и
        показывается в UI рядом с базовым; в off/tempo значения совпадают
        (tempo сам пишет применённый темп в базовый).
        """
        if self._base_bpm is None:
            return self.component_config.bpm
        return self._base_bpm

    def set_bpm(self, bpm: float):
        # заданный темп пере-базирует и состояние, и «базу» для UI: измеренный
        # темп в phase вернёт своё значение из следующей серии битов
        self._base_bpm = bpm
        # ручной темп — ориентир порядка: окно устаканивания начинается заново
        self._create_level_latch(bpm)
        if self.phase_sync:
            # phase: ручной темп пере-базирует период клока, но не трогает
            # якорь сетки; серия измеренных битов вернёт измеренный темп.
            # Прежняя защёлка уровня снимается — уровень задаёт новый тап
            self.bpm.value = bpm
            self.beat_clock.clear_latch()
            self.beat_clock.set_base_bpm(bpm)
            self.send(
                self.beats_stream_control_channel,
                self.beats_stream_control_channel.signal_bpm_updated,
                bpm,
            )
            return
        self._apply_tempo_bpm(bpm)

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
        if self.component_config.follow_bpm:
            clamped = max(
                self.component_config.bpm_min, min(bpm, self.component_config.bpm_max)
            )
            if clamped != bpm:
                self.logger.debug(
                    "follow_bpm: %s out of range [%s..%s] — clamped to %s",
                    bpm,
                    self.component_config.bpm_min,
                    self.component_config.bpm_max,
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
