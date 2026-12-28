import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# pylint: disable-next=no-name-in-module
import pytest
from PySide6.QtWidgets import QApplication

from tests.support.qt_spy import QSignalSpy

_APP = None


@pytest.fixture(scope="session")
def qapp():
    """QApplication (не Core): MainWindow вызывает showMaximized()."""
    global _APP
    if _APP is None:
        _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture
def spy(qapp):
    def _spy(signal):
        return QSignalSpy(signal)

    return _spy


@pytest.fixture
def paced_synth(monkeypatch):
    """Подменить синтез источника на реального времени — метки физичны.

    Без пейсинга ``SynthAudioSource`` выдаёт ~840 тыс. чанков/с (замер):
    секунда wall-clock разворачивается в часы аудио-времени, окно буфера
    осциллограммы (6 с) пролетает за доли миллисекунды, и любой лаг
    GUI-потока выносит метку бита за границу буфера, а поток чанков
    заваливает очередь событий. Тесты, проверяющие доставку чанков и
    положение метки, на загруженном раннере без пейсинга падают.
    """
    from app.lib.component.audio_stream import component as audio_component
    from app.lib.component.audio_stream.audio_source import SynthAudioSource

    def paced(*, bpm):
        return SynthAudioSource(bpm=bpm, paced=True)

    monkeypatch.setattr(audio_component, "SynthAudioSource", paced)
