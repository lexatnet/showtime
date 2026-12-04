"""Канал управления audio_stream (Protocol.AUDIO_CONTROL).

В конфиге UI — источник (source), аудио-компонент — приёмник (target).

Направления сигналов:
- SOURCE_TO_TARGET — запросы UI: ``signal_get_state``, ``signal_action``
  (start/stop), ``signal_set_source`` (выбор источника захвата),
  ``signal_set_sensitivity``;
- TARGET_TO_SOURCE — ответы: ``signal_state``, ``signal_status_updated``,
  ``signal_bpm_detected`` (измеренный BPM — для follow_bpm у timeline),
  ``signal_waveform`` (точка огибающей и акцент бита того же чанка —
  осциллограмма UI).
"""

from dataclasses import dataclass
from enum import StrEnum, auto

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.connection.protocol import Protocol


class AudioControlAction(StrEnum):
    """Команды аудио-компонента: запуск и останов."""

    START = auto()
    STOP = auto()


@dataclass
class AudioControlActionData:
    """Команда управления аудио-компонентом, передаваемая по каналу."""

    action: AudioControlAction


@dataclass
class AudioControlStateData:
    """Состояние аудио-компонента: статус, источник, чувствительность, BPM."""

    status: Status
    source: str
    sensitivity: float
    bpm: float


class AudioControlChannel(BaseChannel["AudioControlChannel"]):
    """Канал управления audio_stream (Protocol.AUDIO_CONTROL)."""

    signal_get_state = Signal()
    signal_state = Signal(AudioControlStateData)
    signal_status_updated = Signal(Status)
    signal_action = Signal(AudioControlActionData)
    signal_set_source = Signal(str)
    signal_set_sensitivity = Signal(float)
    signal_set_waveform_enabled = Signal(bool)
    signal_bpm_detected = Signal(float)
    signal_waveform = Signal(object)  # WaveformChunkData: точка + акцент бита

    signal_decl = [
        SignalDecl("signal_get_state", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_state", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_status_updated", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_action", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_set_source", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_set_sensitivity", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_set_waveform_enabled", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("signal_bpm_detected", SignalDirection.TARGET_TO_SOURCE),
        SignalDecl("signal_waveform", SignalDirection.TARGET_TO_SOURCE),
    ]

    def __init__(
        self,
        /,
        parent: QObject | None,
        *,
        objectName: str,
    ) -> None:
        super().__init__(parent, objectName=objectName, protocol=Protocol.AUDIO_CONTROL)


__all__ = [
    "AudioControlAction",
    "AudioControlActionData",
    "AudioControlChannel",
    "AudioControlStateData",
]
