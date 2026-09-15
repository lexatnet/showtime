"""Компонент audio_stream: захват аудио → анализ → биты.

Наследует BaseBeatsStreamComponent: эмитит signal_beat в существующий
BeatsStreamChannel — потребители (слайдстрим, UI) не меняются.
"""

from .analysis_worker import AnalysisWorker
from .audio_source import (
    AudioSource,
    PulseAudioMonitorSource,
    SynthAudioSource,
)
from .beat_analyzer import BeatAnalyzer, require_aubio
from .component import AudioStreamComponent

__all__ = [
    "AnalysisWorker",
    "AudioSource",
    "AudioStreamComponent",
    "BeatAnalyzer",
    "PulseAudioMonitorSource",
    "SynthAudioSource",
    "require_aubio",
]
