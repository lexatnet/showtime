"""AS3: пробный захват («Проверить») — ядро probe_capture + кнопка формы."""

from unittest.mock import patch

from app.lib.component.audio_stream.audio_sources import (
    ProbeResult,
    probe_capture,
)


class _FakeProcess:
    """Подмена subprocess.Popen: выдаёт заданные чанки float32."""

    def __init__(self, chunks, stderr=b"", exit_code=0):
        self._chunks = list(chunks)
        self.stdout = self
        self.stderr = None if not stderr else _Reader(stderr)
        self.returncode = exit_code
        self.killed = False

    def read(self, _size):
        if self._chunks:
            return self._chunks.pop(0)
        return b""

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 0


class _Reader:
    def __init__(self, data: bytes):
        self._data = data

    def read(self, _size=None):
        data = self._data
        self._data = b""
        return data


def _float_chunk(*values: float) -> bytes:
    import struct

    return b"".join(struct.pack("<f", v) for v in values)


def test_probe_signal():
    process = _FakeProcess([_float_chunk(0.0, 0.5), _float_chunk(0.3)])
    with patch("subprocess.Popen", return_value=process):
        result = probe_capture(device=None, duration=0.05)
    assert isinstance(result, ProbeResult)
    assert result.status == "signal"
    assert result.max_amplitude == 0.5
    assert process.killed


def test_probe_silence():
    process = _FakeProcess([_float_chunk(0.0, 0.0)])
    with patch("subprocess.Popen", return_value=process):
        result = probe_capture(device=None, duration=0.05)
    assert result.status == "silence"
    assert "suspended" in result.message or "play" in result.message


def test_probe_no_data_is_error():
    process = _FakeProcess([], stderr=b"failed to connect")
    with patch("subprocess.Popen", return_value=process):
        result = probe_capture(device=None, duration=0.05)
    assert result.status == "error"
    assert "failed to connect" in result.message


def test_probe_popen_error():
    with patch("subprocess.Popen", side_effect=OSError("no parec")):
        result = probe_capture(device=None, duration=0.05)
    assert result.status == "error"
    assert "no parec" in result.message


def test_probe_uses_default_monitor_when_device_none():
    captured: dict = {}

    def fake_popen(cmd, **_kwargs):
        captured["cmd"] = cmd
        return _FakeProcess([_float_chunk(0.5)])

    with patch("subprocess.Popen", side_effect=fake_popen):
        probe_capture(device=None, duration=0.05)
    assert "@DEFAULT_MONITOR@" in captured["cmd"]
    assert "--latency-msec=30" in captured["cmd"]


def test_probe_uses_explicit_device():
    captured: dict = {}

    def fake_popen(cmd, **_kwargs):
        captured["cmd"] = cmd
        return _FakeProcess([_float_chunk(0.5)])

    with patch("subprocess.Popen", side_effect=fake_popen):
        probe_capture(device="alsa_output.x.monitor", duration=0.05)
    assert "alsa_output.x.monitor" in captured["cmd"]


def test_editor_probe_button_reports_result(qapp, monkeypatch):
    from app.lib.component.ui.config_editor.audio_source_editor import AudioDeviceInput

    editor = AudioDeviceInput("alsa_output.test.monitor")
    monkeypatch.setattr(
        "app.lib.util.async_task.AsyncTask.run",
        lambda self, pool=None: self._finish(
            ProbeResult("signal", 0.42, "")
        ),
    )
    editor.run_probe()
    qapp.processEvents()
    qapp.processEvents()
    assert "0.42" in editor._hint.text()
    assert editor._probe_button.isEnabled()
    editor.deleteLater()
    qapp.processEvents()


def test_editor_probe_button_disabled_while_running(qapp, monkeypatch):
    from app.lib.component.ui.config_editor.audio_source_editor import AudioDeviceInput

    editor = AudioDeviceInput(None)
    monkeypatch.setattr(
        "app.lib.util.async_task.AsyncTask.run", lambda self, pool=None: None
    )  # захват «висит»
    editor.run_probe()
    assert not editor._probe_button.isEnabled()
    assert "2 seconds" in editor._hint.text() or "Capturing" in editor._hint.text()
    editor.deleteLater()
    qapp.processEvents()


def test_real_subprocess_spec_matches_parec():
    """Параметры команды совпадают с AudioSource (float32le, latency 30)."""
    import inspect

    source_text = inspect.getsource(probe_capture)
    assert "--format=float32le" in source_text
    assert "--latency-msec=30" in source_text
    assert "@DEFAULT_MONITOR@" in source_text
