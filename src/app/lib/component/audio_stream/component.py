"""Компонент audio_stream: захват аудио → анализ → биты (этапы 1–3).

Наследует BaseBeatsStreamComponent: эмитит signal_beat в существующий
BeatsStreamChannel — потребители (слайдстрим, UI) не меняются.
Управление — по Protocol.AUDIO_CONTROL (AudioControlChannel): start/stop,
выбор источника захвата, чувствительность; измеренный BPM отдаётся обратно
(signal_bpm_detected — для follow_bpm у timeline).
Захват/анализ — в worker-потоке (QThread, по образцу SlidePixmapCache);
компонент в GUI-потоке получает готовые решения «бит» через queued-сигнал.
"""

import logging
from fractions import Fraction

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QThread, Slot

from app.lib.channel.audio_stream_control import (
    AudioControlAction,
    AudioControlActionData,
    AudioControlChannel,
    AudioControlStateData,
)
from app.lib.channel.base import (
    ExceptionChannelNotReady,
    ExceptionConnectTargetAsSource,
)
from app.lib.channel.beats_stream_control import (
    BeatsStreamControlAction,
    BeatsStreamControlActionData,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.component.beats_stream.base import BaseBeatsStreamComponent
from app.lib.dto.component.audio_stream.config import (
    AudioStreamComponentConfig,
)
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.connection.protocol import Protocol

from .analysis_worker import AnalysisWorker
from .audio_source import (
    PulseAudioMonitorSource,
    SynthAudioSource,
    WasapiLoopbackSource,
)
from .beat_analyzer import BeatAnalyzer

logger = logging.getLogger(__name__)


class AudioStreamComponent(BaseBeatsStreamComponent[AudioStreamComponentConfig]):
    """Источник битов из аудио: захват → aubio-анализ → signal_beat."""

    def __init__(self, /, parent=..., *, config=...) -> None:
        super().__init__(parent, config=config)
        self._thread: QThread | None = None
        self._worker: AnalysisWorker | None = None
        self._audio_control_channel: AudioControlChannel | None = None
        self._status: Status = Status.PAUSED
        self._source_name: str = self.config.source
        self._sensitivity: float = self.config.sensitivity
        self._last_bpm: float = 0.0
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
            beats_per_pattern=self.config.beats_per_pattern,
        )
        self._thread = QThread(self)
        self._worker.moveToThread(self._thread)
        self._worker.beat_detected.connect(self._on_worker_beat)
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

    def _create_source(self):
        """Источник по текущему выбору: synth | pulse | wasapi."""
        if self._source_name == "pulse":
            return PulseAudioMonitorSource(sample_rate=self.config.sample_rate)
        if self._source_name == "wasapi":
            return WasapiLoopbackSource(
                sample_rate=self.config.sample_rate,
                device=self.config.device,
            )
        return SynthAudioSource(bpm=self.config.synth_bpm)

    # ------------------------- worker → GUI ------------------------------

    @Slot(float, float, int)
    def _on_worker_beat(self, accent: float, bpm: float, beat_index: int) -> None:
        """Бит от worker'а (queued): собрать DTO Beat и эмитить."""
        self._last_bpm = bpm
        accent_fraction = Fraction(max(0.0, min(accent, 1.0))).limit_denominator(1000)
        beat = Beat(
            pattern_id="audio",
            pattern_name="audio",
            pattern_part=PatternPart(
                Fraction(
                    beat_index % self.config.beats_per_pattern,
                    self.config.beats_per_pattern,
                )
            ),
            pattern_accent=PatternAccent(accent_fraction),
            origin=BeatOrigin.AUDIO,
        )
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("audio beat: bpm=%.1f accent=%.2f", bpm, accent)
        self.send(
            self.beats_stream_channel,
            self.beats_stream_channel.signal_beat,
            beat,
        )
        # измеренный BPM наружу (follow_bpm у timeline — отдельный пункт)
        try:
            self.send(
                self.audio_control_channel,
                self.audio_control_channel.signal_bpm_detected,
                bpm,
            )
        except ExceptionChannelNotReady:
            pass
        # follow_bpm у timeline: измеренный BPM уходит в общий control-канал
        # (timeline с follow_bpm=True ограничит подстройку bpm_min..bpm_max)
        try:
            self.send(
                self.beats_stream_control_channel,
                self.beats_stream_control_channel.signal_set_bpm,
                bpm,
            )
        except ExceptionChannelNotReady:
            pass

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
                payload,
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
