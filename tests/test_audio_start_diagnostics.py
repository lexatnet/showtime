"""AS4: диагностика старта — warning при device, отсутствующем в pactl."""

import logging
from unittest.mock import patch

from app.lib.component.audio_stream import audio_source
from app.lib.component.audio_stream.audio_source import PulseAudioMonitorSource
from app.lib.component.audio_stream.audio_sources import (
    PulseSource,
    PulseSourcesResult,
)

RESULT_OK = PulseSourcesResult(
    sources=[
        PulseSource("alsa_output.good.monitor", "Monitor of Good", True),
        PulseSource("alsa_input.mic", "Mic", False),
    ]
)


def _reset_flag():
    audio_source._PACTL_PROBLEM_WARNED = False


def test_unknown_device_warns_with_monitor_list(caplog):
    _reset_flag()
    source = PulseAudioMonitorSource(device="alsa_output.bad.monitor")
    with (
        patch(
            "app.lib.component.audio_stream.audio_sources.list_pulse_sources",
            return_value=RESULT_OK,
        ),
        caplog.at_level(logging.WARNING),
    ):
        source._warn_unknown_device()
    messages = [r.getMessage() for r in caplog.records]
    assert any("alsa_output.bad.monitor" in m for m in messages)
    assert any("alsa_output.good.monitor" in m for m in messages)


def test_known_device_does_not_warn(caplog):
    _reset_flag()
    source = PulseAudioMonitorSource(device="alsa_output.good.monitor")
    with (
        patch(
            "app.lib.component.audio_stream.audio_sources.list_pulse_sources",
            return_value=RESULT_OK,
        ),
        caplog.at_level(logging.WARNING),
    ):
        source._warn_unknown_device()
    assert caplog.records == []


def test_pactl_problem_warns_once(caplog):
    _reset_flag()
    source = PulseAudioMonitorSource(device="alsa_output.any.monitor")
    problem_result = PulseSourcesResult([], problem="pactl not found")
    with (
        patch(
            "app.lib.component.audio_stream.audio_sources.list_pulse_sources",
            return_value=problem_result,
        ),
        caplog.at_level(logging.WARNING),
    ):
        source._warn_unknown_device()
        source._warn_unknown_device()
    warnings_count = sum(1 for r in caplog.records if "cannot verify" in r.getMessage())
    assert warnings_count == 1


def test_start_calls_warning_when_device_set(caplog):
    _reset_flag()
    source = PulseAudioMonitorSource(device="alsa_output.bad.monitor")

    def fake_list():
        return RESULT_OK

    calls: list = []

    with (
        patch(
            "app.lib.component.audio_stream.audio_sources.list_pulse_sources",
            side_effect=lambda: calls.append(1) or RESULT_OK,
        ),
        patch("subprocess.Popen", return_value=_FakePopen()),
        caplog.at_level(logging.WARNING),
    ):
        source.start()
        source.stop()
    assert calls, "list_pulse_sources должен вызываться из start() при device"


class _FakePopen:
    """Минимальный подменяемый процесс для start()/stop()."""

    stdout = None
    stderr = None
    returncode = 0

    def poll(self):
        return 0

    def kill(self):
        pass

    def wait(self, timeout=None):
        return 0

    def terminate(self):
        pass


def test_start_without_device_skips_check(caplog):
    _reset_flag()
    source = PulseAudioMonitorSource(device=None)
    with (
        patch(
            "app.lib.component.audio_stream.audio_sources.list_pulse_sources",
            side_effect=AssertionError("не должен вызываться без device"),
        ),
        patch("subprocess.Popen", return_value=_FakePopen()),
    ):
        source.start()
        source.stop()
    assert caplog.records == []
