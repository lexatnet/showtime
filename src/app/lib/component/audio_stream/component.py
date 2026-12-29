"""Компонент audio_stream: захват аудио → анализ → биты.

Наследует BaseBeatsStreamComponent: эмитит signal_beat в существующий
BeatsStreamChannel — потребители (слайдстрим, UI) не меняются.
Управление — по Protocol.AUDIO_CONTROL (AudioControlChannel): start/stop,
выбор источника захвата, чувствительность; измеренный BPM отдаётся обратно
в UI (signal_bpm_detected).
Измеренные биты с монотонной меткой времени идут по Protocol.AUDIO_CLOCK
(AudioClockChannel) — только таймлайну, который по ним подстраивает темп и
фазу; в общий поток битов метка едет полем Beat.t_ns.
Захват/анализ — в worker-потоке (QThread, по образцу SlidePixmapCache);
компонент в GUI-потоке получает готовые решения «бит» через queued-сигнал.
"""

import logging
from dataclasses import replace
from fractions import Fraction

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QThread, Slot

from app.lib.channel.audio_clock import AudioClockChannel
from app.lib.channel.audio_stream_control import (
    AudioControlAction,
    AudioControlActionData,
    AudioControlChannel,
    AudioControlStateData,
)
from app.lib.channel.base import (
    ExceptionChannelNotReady,
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
)
from app.lib.channel.beats_stream_control import (
    BeatsStreamControlAction,
    BeatsStreamControlActionData,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.component.beats_stream.base import BaseBeatsStreamComponent
from app.lib.dto.component.audio_stream.beat_timing import BeatTiming
from app.lib.dto.component.audio_stream.config import (
    AudioStreamComponentConfig,
)
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.connection.envelope import unwrap
from app.lib.dto.connection.protocol import Protocol

from .analysis_worker import AnalysisWorker
from .audio_source import (
    PulseAudioMonitorSource,
    SynthAudioSource,
    WasapiLoopbackSource,
)
from .beat_analyzer import BeatAnalyzer

logger = logging.getLogger(__name__)

# Задержка «звук в миксе → чанк у нас» по типу источника: устройство +
# ресемплер + буфер графа, изнутри процесса ненаблюдаема (pactl на
# pipewire-pulse отдаёт 0.0). Снимается вычитанием из реконструированного
# времени бита; уточняется клик-лупбэком (конфиг capture_latency_ms).
DEFAULT_CAPTURE_LATENCY_MS: dict[str, float] = {
    "synth": 0.0,
    "pulse": 30.0,
    "wasapi": 20.0,
}


class AudioStreamComponent(BaseBeatsStreamComponent[AudioStreamComponentConfig]):
    """Источник битов из аудио: захват → aubio-анализ → signal_beat."""

    def __init__(self, /, parent=..., *, component_config=..., app_config=...) -> None:
        super().__init__(
            parent, component_config=component_config, app_config=app_config
        )
        self._thread: QThread | None = None
        self._worker: AnalysisWorker | None = None
        self._audio_control_channel: AudioControlChannel | None = None
        self._audio_clock_channel: AudioClockChannel | None = None
        self._status: Status = Status.PAUSED
        self._source_name: str = self.component_config.source
        self._sensitivity: float = self.component_config.sensitivity
        self._last_bpm: float = 0.0
        # последний бит с компенсированной задержкой захвата: наружу пока
        # не уходит, только диагностика
        self._last_beat_timing: BeatTiming | None = None
        self._waveform_enabled = False
        self._source = None  # живой источник: нужен для разблокировки read()

    # ------------------------- channels ---------------------------------

    def connect_channel(self, role: ConnectionRole, channel) -> bool:
        if isinstance(channel, AudioControlChannel):
            if role != ConnectionRole.TARGET:
                raise ExceptionConnectTargetAsSource(
                    channel,
                    "audio_stream is target-only for the audio_control protocol",
                )
            # свойство создаёт и привязывает канал компонента
            own_channel = self.audio_control_channel
            channel.connect_target_channel(own_channel)
            return True
        if isinstance(channel, AudioClockChannel):
            if role != ConnectionRole.SOURCE:
                raise ExceptionConnectSourceAsTarget(
                    channel,
                    "audio_stream is source-only for the audio_clock protocol",
                )
            channel.connect_source_channel(self.audio_clock_channel)
            return True
        return super().connect_channel(role, channel)

    @property
    def audio_control_channel(self) -> AudioControlChannel:
        if self._audio_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.AUDIO_CONTROL}"
            channel = AudioControlChannel(parent=self, objectName=channel_name)
            channel.signal_action.connect(self._on_audio_control_action)
            channel.signal_get_state.connect(self._on_audio_control_get_state)
            channel.signal_set_source.connect(self._on_set_source)
            channel.signal_set_sensitivity.connect(self._on_set_sensitivity)
            channel.signal_set_waveform_enabled.connect(self._on_set_waveform_enabled)
            self._audio_control_channel = channel
        return self._audio_control_channel

    @property
    def audio_clock_channel(self) -> AudioClockChannel:
        """Канал измеренных битов (Protocol.AUDIO_CLOCK): только источник."""
        if self._audio_clock_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.AUDIO_CLOCK}"
            self._audio_clock_channel = AudioClockChannel(
                parent=self, objectName=channel_name
            )
        return self._audio_clock_channel

    # ------------------------- lifecycle --------------------------------

    @property
    def status(self) -> Status:
        """Статус компонента; смена уходит в оба control-канала (если готовы)."""
        return self._status

    @status.setter
    def status(self, status: Status) -> None:
        self._status = status
        for channel in (self.beats_stream_control_channel, self.audio_control_channel):
            # каналы могут быть не слинкованы (компонент стартует напрямую
            # из теста без Host) — статус всё равно фиксируется
            try:
                self.send(channel, channel.signal_status_updated, status)
            except ExceptionChannelNotReady:
                logger.debug("channel not ready — status %s kept", status)

    def start(self) -> None:
        logger.info("start")
        if self._thread is not None:
            return
        source = self._create_source()
        self._source = source
        analyzer = BeatAnalyzer(
            sample_rate=source.sample_rate,
            sensitivity=self._sensitivity,
        )
        self._worker = AnalysisWorker(
            source=source,
            analyzer=analyzer,
            beats_per_pattern=self.component_config.beats_per_pattern,
        )
        self._thread = QThread(self)
        self._worker.moveToThread(self._thread)
        self._worker.beat_detected.connect(self._on_worker_beat)
        self._worker.beat_timed.connect(self._on_worker_beat_timing)
        self._worker.waveform_chunk.connect(self._on_worker_waveform)
        self._worker.set_waveform_enabled(self._waveform_enabled)
        self._worker.finished.connect(self._thread.quit)
        self._thread.started.connect(self._worker.run)
        self._thread.start()
        self.status = Status.STARTED

    def stop(self) -> None:
        logger.info("stop")
        if self._worker is not None:
            self._worker.request_stop()
        # сначала убить источник: parec.terminate() закрывает его stdout,
        # блокирующий read() в воркере вернётся и цикл chunks() выйдет —
        # иначе (тихий monitor) воркер висит в read() вечно, wait(2000)
        # истекает и не-daemon поток не даёт процессу завершиться
        if self._source is not None:
            try:
                self._source.stop()
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("audio source stop failed")
            self._source = None
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(2000)
            self._thread = None
            self._worker = None
        self.status = Status.PAUSED

    def on_application_exit(self) -> None:
        """Остановить захват и worker-поток: приложение завершается."""
        self.stop()

    def _create_source(self):
        """Источник по текущему выбору: synth | pulse | wasapi."""
        if self._source_name == "pulse":
            return PulseAudioMonitorSource(
                sample_rate=self.component_config.sample_rate,
                latency_msec=self.component_config.latency_msec,
            )
        if self._source_name == "wasapi":
            return WasapiLoopbackSource(
                sample_rate=self.component_config.sample_rate,
                device=self.component_config.device,
            )
        return SynthAudioSource(bpm=self.component_config.synth_bpm)

    # ------------------------- worker → GUI ------------------------------

    @Slot(float, float, int, object)
    def _on_worker_beat(
        self, accent: float, bpm: float, beat_index: int, timing: BeatTiming
    ) -> None:
        """Бит от worker'а (queued): собрать DTO Beat и эмитить.

        Метка времени приходит вместе с битом (тот же ``BeatTiming``, что у
        ``beat_timed``), поэтому ``Beat.t_ns`` — время этого бита, а не
        предыдущего: порядок двух queued-сигналов значения не имеет.
        """
        self._last_bpm = bpm
        accent_fraction = Fraction(max(0.0, min(accent, 1.0))).limit_denominator(1000)
        beat = Beat(
            pattern_id="audio",
            pattern_name="audio",
            pattern_part=PatternPart(
                Fraction(
                    beat_index % self.component_config.beats_per_pattern,
                    self.component_config.beats_per_pattern,
                )
            ),
            pattern_accent=PatternAccent(accent_fraction),
            source=self.name,
            origin=BeatOrigin.AUDIO,
            t_ns=self._compensated_timing(timing).t_beat_ns,
        )
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("audio beat: bpm=%.1f accent=%.2f", bpm, accent)
        self.send(
            self.beats_stream_channel,
            self.beats_stream_channel.signal_beat,
            beat,
        )
        # измеренный BPM наружу — в UI (signal_bpm_detected по audio_control)
        try:
            self.send(
                self.audio_control_channel,
                self.audio_control_channel.signal_bpm_detected,
                bpm,
            )
        except ExceptionChannelNotReady:
            pass
        # в beats_stream_control BPM НЕ отправляется: канал у audio — TARGET,
        # эмит гасил себя сам, а у timeline TARGET того же протокола — линк
        # невозможен по ролям. Измеренный темп пойдёт отдельным
        # однонаправленным протоколом audio_clock

    @Slot(object)
    def _on_worker_beat_timing(self, envelope) -> None:
        """Бит с меткой времени от worker'а: компенсировать задержку захвата.

        Worker датирует бит по модели «сэмпл ↔ время», то есть временем
        попадания сэмпла в наш буфер. Звук в миксе был раньше на задержку
        устройства и ресемплера — она известна только здесь (тип источника
        видит лишь audio_stream) и вычитается из метки. Компенсированная
        метка уходит приёмникам `audio_clock` (таймлайн) как есть.
        """
        payload = unwrap(envelope)
        if not isinstance(payload, BeatTiming):
            return
        self._last_beat_timing = self._compensated_timing(payload)
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug(
                "audio beat timed: t_beat_ns=%d latency_ms=%.1f",
                self._last_beat_timing.t_beat_ns,
                self.capture_latency_ms,
            )
        try:
            self.send(
                self.audio_clock_channel,
                self.audio_clock_channel.signal_beat,
                self._last_beat_timing,
            )
        except ExceptionChannelNotReady:
            # таймлайна в конфиге нет (или линковка не закончена) —
            # измерение некому слушать, поведение не меняется
            pass

    def _compensated_timing(self, timing: BeatTiming) -> BeatTiming:
        """Метка бита за вычетом задержки захвата (устройство + ресемплер)."""
        latency_ns = int(round(self.capture_latency_ms * 1_000_000))
        return replace(timing, t_beat_ns=timing.t_beat_ns - latency_ns)

    def _compensated_chunk(self, chunk: WaveformChunkData) -> WaveformChunkData:
        """Чанк огибающей: время бита — в акустической шкале.

        Точки волны остаются во времени захвата (это шкала буфера), а время
        бита приводится к той же шкале, где живут `Beat.t_ns` и сетка
        таймлайна: метка воркера минус задержка захвата.
        """
        if chunk.beat_t_ns is None:
            return chunk
        latency_ns = int(round(self.capture_latency_ms * 1_000_000))
        return replace(chunk, beat_t_ns=chunk.beat_t_ns - latency_ns)

    @property
    def capture_latency_ms(self) -> float:
        """Эффективная задержка захвата: конфиг главнее дефолта по типу."""
        if self.component_config.capture_latency_ms is not None:
            return float(self.component_config.capture_latency_ms)
        return DEFAULT_CAPTURE_LATENCY_MS.get(self._source_name, 0.0)

    def set_waveform_enabled(self, enabled: bool) -> None:
        """Включить/выключить передачу огибающей (осциллограмма)."""
        self._waveform_enabled = bool(enabled)
        if self._worker is not None:
            self._worker.set_waveform_enabled(self._waveform_enabled)

    @Slot(object)
    def _on_worker_waveform(self, payload) -> None:
        """Огибающая чанка от worker'а (queued): проброс в control-канал.

        Payload (WaveformChunkData) несёт точку волны и акцент бита того же
        чанка — маркер попадает в нужную точку без сверки порядка сигналов.
        Поток остановлен — queued-хвост не пересылать: иначе после stop()
        виджет продолжает «дорисовывать» старьё.
        """
        if not self._waveform_enabled or self._worker is None:
            return
        try:
            self.send(
                self.audio_control_channel,
                self.audio_control_channel.signal_waveform,
                self._compensated_chunk(payload),
            )
        except ExceptionChannelNotReady:
            pass  # UI не подключён (или канал не готов) — огибающая никому не нужна

    # ------------------------- audio control ------------------------------

    def _on_audio_control_action(self, action: AudioControlActionData) -> None:
        logger.debug("on_signal_audio_control_action: %s", action.action)
        if action.action == AudioControlAction.START:
            self.start()
        elif action.action == AudioControlAction.STOP:
            self.stop()

    def _on_audio_control_get_state(self) -> None:
        try:
            self.send(
                self.audio_control_channel,
                self.audio_control_channel.signal_state,
                AudioControlStateData(
                    status=self._status,
                    source=self._source_name,
                    sensitivity=self._sensitivity,
                    bpm=self._last_bpm,
                ),
            )
        except ExceptionChannelNotReady:
            logger.debug("audio control channel not ready — state skipped")

    def _on_set_source(self, source: str) -> None:
        logger.info("set source: %s", source)
        restart = self._thread is not None
        if restart:
            self.stop()
        self._source_name = source
        if restart:
            self.start()

    def _on_set_sensitivity(self, sensitivity: float) -> None:
        logger.info("set sensitivity: %.2f", sensitivity)
        self._sensitivity = max(0.1, min(sensitivity, 4.0))
        # применяется при следующем старте захвата (анализатор создаётся там)

    def _on_set_waveform_enabled(self, enabled: bool) -> None:
        logger.debug("set waveform enabled: %s", enabled)
        self.set_waveform_enabled(enabled)

    # ------------------------- beats control (общий) ----------------------

    def on_signal_beats_stream_control_action(
        self, action: BeatsStreamControlActionData
    ) -> None:
        logger.debug("on_signal_beats_stream_control_action: %s", action.action)
        if action.action == BeatsStreamControlAction.START:
            self.start()
        elif action.action == BeatsStreamControlAction.STOP:
            self.stop()

    def on_signal_beats_stream_control_get_state(self) -> None:
        logger.debug("on_signal_beats_stream_control_get_state")

    def on_signal_beats_stream_control_set_bpm(self, bpm) -> None:
        # BPM задаёт аудио, а не control-канал; игнорируем осознанно
        logger.debug("set_bpm ignored by audio_stream: %.1f", bpm)


__all__ = ["AudioStreamComponent"]
