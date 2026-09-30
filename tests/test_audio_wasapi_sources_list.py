"""Wasapi-список устройств и source-aware редактор (этап Win-2)."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.lib.component.audio_stream.audio_sources import (
    list_capture_sources,
    list_wasapi_sources,
    probe_capture,
)


def _fake_sc(monkeypatch, microphones=None, error=None):
    sc = MagicMock()
    if error is not None:
        sc.all_microphones.side_effect = error
    else:
        sc.all_microphones.return_value = microphones or []
    monkeypatch.setitem(__import__("sys").modules, "soundcard", sc)
    return sc


LOOPBACK = SimpleNamespace(name="Speakers (loopback)", isloopback=True)
PHYSICAL = SimpleNamespace(name="Microphone", isloopback=False)


class TestListWasapiSources:
    def test_loopback_first_and_marked_monitor(self, monkeypatch):
        _fake_sc(monkeypatch, [PHYSICAL, LOOPBACK])
        result = list_wasapi_sources()
        assert result.problem is None
        assert [s.name for s in result.sources] == [
            "Speakers (loopback)",
            "Microphone",
        ]
        assert result.sources[0].is_monitor
        assert not result.sources[1].is_monitor

    def test_import_failure_is_problem_not_crash(self, monkeypatch):
        monkeypatch.setitem(
            __import__("sys").modules, "soundcard", None
        )  # import вернёт None? нет — ImportError на None нельзя; патчим import
        import builtins

        original_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "soundcard":
                raise ImportError("no module")
            return original_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", fake_import)
        result = list_wasapi_sources()
        assert result.sources == []
        assert "soundcard unavailable" in result.problem

    def test_enumeration_failure_is_problem(self, monkeypatch):
        _fake_sc(monkeypatch, error=RuntimeError("COM broke"))
        result = list_wasapi_sources()
        assert result.sources == []
        assert "soundcard failed" in result.problem


class TestListCaptureSources:
    def test_wasapi_dispatch(self, monkeypatch):
        _fake_sc(monkeypatch, [LOOPBACK])
        result = list_capture_sources("wasapi")
        assert result.sources[0].name == "Speakers (loopback)"

    def test_pulse_dispatch(self, monkeypatch):
        with patch(
            "app.lib.component.audio_stream.audio_sources.list_pulse_sources"
        ) as pulse:
            pulse.return_value = "pulse-result"
            assert list_capture_sources("pulse") == "pulse-result"
            pulse.assert_called_once_with()


class TestProbeWasapi:
    def test_probe_signal(self, monkeypatch):
        import numpy as np

        def fake_chunks(self):
            yield np.full(512, 0.5, dtype=np.float32)

        monkeypatch.setattr(
            "app.lib.component.audio_stream.audio_source."
            "WasapiLoopbackSource.chunks",
            fake_chunks,
        )
        result = probe_capture("Speakers (loopback)", source="wasapi")
        assert result.status == "signal"
        assert result.max_amplitude == pytest.approx(0.5)

    def test_probe_silence(self, monkeypatch):
        import numpy as np

        monkeypatch.setattr(
            "app.lib.component.audio_stream.audio_source."
            "WasapiLoopbackSource.chunks",
            lambda self: iter([np.zeros(512, dtype=np.float32)]),
        )
        result = probe_capture(None, source="wasapi")
        assert result.status == "silence"

    def test_probe_error(self, monkeypatch):
        def boom(self):
            raise RuntimeError("device busy")
            yield  # pragma: no cover — генератор

        monkeypatch.setattr(
            "app.lib.component.audio_stream.audio_source."
            "WasapiLoopbackSource.chunks",
            boom,
        )
        result = probe_capture(None, source="wasapi")
        assert result.status == "error"
        assert "device busy" in result.message


__all__ = ["TestListCaptureSources", "TestListWasapiSources", "TestProbeWasapi"]
