"""WasapiLoopbackSource: выбор устройства и формат чанков (моки soundcard)."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

from app.lib.component.audio_stream.audio_source import WasapiLoopbackSource


def _fake_sc(monkeypatch, loopbacks, default_speaker, recorded=None):
    """Заглушка модуля soundcard: all_microphones / get_microphone."""
    sc = MagicMock()
    sc.all_microphones.return_value = loopbacks
    sc.default_speaker.return_value = SimpleNamespace(id="spk1")
    sc.get_microphone.side_effect = lambda mic_id, include_loopback: next(
        (m for m in loopbacks if m.id == mic_id), None
    )

    def _recorder_factory(mic):
        recorder = MagicMock()
        recorder.__enter__ = MagicMock(return_value=recorder)
        recorder.__exit__ = MagicMock(return_value=False)
        recorder.record.side_effect = lambda numframes: (
            recorded.pop(0) if recorded else np.zeros((numframes, 2))
        )
        mic.recorder.return_value = recorder
        return recorder

    for mic in loopbacks:
        mic.recorder.side_effect = lambda *a, _mic=mic, **kw: _recorder_factory(_mic)
    monkeypatch.setitem(__import__("sys").modules, "soundcard", sc)
    return sc


LOOPBACKS = [
    SimpleNamespace(
        id="spk1", name="Speakers (loopback)", channels=[0, 1], recorder=MagicMock()
    ),
    SimpleNamespace(
        id="spk2", name="HDMI (loopback)", channels=[0, 1], recorder=MagicMock()
    ),
]


class TestWasapiLoopbackSource:
    def test_default_device_is_default_speaker_loopback(self, monkeypatch):
        sc = _fake_sc(monkeypatch, LOOPBACKS, None)
        source = WasapiLoopbackSource()
        source._pick_microphone()
        sc.get_microphone.assert_called_once_with("spk1", include_loopback=True)

    def test_device_found_by_name(self, monkeypatch):
        _fake_sc(monkeypatch, LOOPBACKS, None)
        source = WasapiLoopbackSource(device="HDMI (loopback)")
        assert source._pick_microphone() is LOOPBACKS[1]

    def test_unknown_device_warns_and_returns_none(self, monkeypatch, caplog):
        _fake_sc(monkeypatch, LOOPBACKS, None)
        source = WasapiLoopbackSource(device="no-such")
        with caplog.at_level("WARNING"):
            assert source._pick_microphone() is None
        assert "not found among WASAPI loopback" in caplog.text

    def test_chunks_are_float32_mono(self, monkeypatch):
        recorded = [np.full((4, 2), 0.5), np.zeros((4, 2))]
        _fake_sc(monkeypatch, LOOPBACKS, None, recorded=recorded)
        source = WasapiLoopbackSource(sample_rate=44100, chunk_size=4)
        chunks = []
        for chunk in source.chunks():
            chunks.append(chunk)
            if len(chunks) == 2:
                break
        assert chunks[0].dtype == np.float32
        assert chunks[0].shape == (4,)
        assert np.allclose(chunks[0], 0.5)

    def test_stop_unblocks_chunks(self, monkeypatch):
        _fake_sc(monkeypatch, LOOPBACKS, None, recorded=[np.ones((4, 2))])
        source = WasapiLoopbackSource(sample_rate=44100, chunk_size=4)
        it = iter(source.chunks())
        first = next(it)
        assert first.shape == (4,)
        source.stop()
        # генератор завершается сам (кадры закончились, флаг выставлен)
        with pytest.raises(StopIteration):
            next(it)

    def test_create_source_wasapi_passes_device(self):
        from app.lib.component.audio_stream.component import AudioStreamComponent
        from app.lib.dto.component.audio_stream.config import (
            AudioStreamComponentConfig,
        )

        component = AudioStreamComponent(
            parent=None,
            component_config=AudioStreamComponentConfig(
                type="audio_stream",
                name="audio",
                source="wasapi",
                device="Speakers (loopback)",
            ),
        )
        source = component._create_source()
        assert isinstance(source, WasapiLoopbackSource)
        assert source.device == "Speakers (loopback)"
        assert source.sample_rate == 44100


__all__ = ["TestWasapiLoopbackSource"]
