"""AS1: ядро списка источников PulseAudio (audio_sources.py)."""

import subprocess
from unittest.mock import patch

from app.lib.component.audio_stream.audio_sources import (
    _parse_sources,
    list_pulse_sources,
)

PACTL_OUTPUT = """Source #54
\tState: SUSPENDED
\tName: alsa_output.usb-jabra.analog-stereo.monitor
\tDescription: Monitor of Jabra EVOLVE 20 MS Analog Stereo
\tDriver: PipeWire

Source #55
\tState: SUSPENDED
\tName: alsa_input.usb-jabra.mono-fallback
\tDescription: Jabra EVOLVE 20 MS Analog Stereo
\tDriver: PipeWire

Source #56
\tState: SUSPENDED
\tName: alsa_output.pci-0000_00_1f.3.analog-stereo.monitor
\tDescription: Monitor of Built-in Audio Analog Stereo
\tDriver: PipeWire
"""


def test_parse_sources_splits_monitors_and_inputs():
    sources = _parse_sources(PACTL_OUTPUT)
    assert len(sources) == 3
    monitors = [s for s in sources if s.is_monitor]
    inputs = [s for s in sources if not s.is_monitor]
    assert [s.name for s in monitors] == [
        "alsa_output.usb-jabra.analog-stereo.monitor",
        "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor",
    ]
    assert [s.name for s in inputs] == ["alsa_input.usb-jabra.mono-fallback"]


def test_parse_sources_descriptions():
    sources = _parse_sources(PACTL_OUTPUT)
    by_name = {s.name: s for s in sources}
    assert (
        by_name["alsa_output.usb-jabra.analog-stereo.monitor"].description
        == "Monitor of Jabra EVOLVE 20 MS Analog Stereo"
    )


def test_parse_sources_falls_back_to_name_without_description():
    sources = _parse_sources("Source #1\n\tName: lone.source\n")
    assert sources == [
        type(sources[0])("lone.source", "lone.source", False)
    ]  # noqa: F821


def test_list_runs_subprocess_and_sorts_monitors_first():
    with (
        patch("shutil.which", return_value="/usr/bin/pactl"),
        patch(
            "subprocess.run",
            return_value=subprocess.CompletedProcess([], 0, PACTL_OUTPUT, ""),
        ),
    ):
        result = list_pulse_sources()
    assert result.problem is None
    # мониторы первыми
    assert result.sources[0].is_monitor
    assert result.sources[-1].is_monitor is False


def test_list_without_pactl_is_empty_with_reason():
    with patch("shutil.which", return_value=None):
        result = list_pulse_sources()
    assert result.sources == []
    assert result.problem is not None
    assert "pactl" in result.problem


def test_list_pactl_error_is_empty_with_reason():
    with (
        patch("shutil.which", return_value="/usr/bin/pactl"),
        patch(
            "subprocess.run",
            return_value=subprocess.CompletedProcess([], 1, "", "connection refused"),
        ),
    ):
        result = list_pulse_sources()
    assert result.sources == []
    assert result.problem is not None
    assert "connection refused" in result.problem


def test_list_timeout_is_empty_with_reason():
    with (
        patch("shutil.which", return_value="/usr/bin/pactl"),
        patch(
            "subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="pactl", timeout=5),
        ),
    ):
        result = list_pulse_sources()
    assert result.sources == []
    assert result.problem is not None
