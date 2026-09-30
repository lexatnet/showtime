"""AS2: форма audio_stream в config_editor (choice + device)."""

from PySide6.QtWidgets import QComboBox  # pylint: disable=no-name-in-module

from app.lib.component.audio_stream.audio_sources import (
    PulseSource,
    PulseSourcesResult,
)
from app.lib.component.ui.config_editor.audio_source_editor import AudioDeviceInput
from app.lib.component.ui.config_editor.component_form import ComponentEditDialog

AUDIO_COMPONENT = {
    "type": "audio_stream",
    "name": "audio",
    "source": "pulse",
    "device": "alsa_output.test.monitor",
    "sensitivity": 1.5,
    "beats_per_pattern": 4,
    "sample_rate": 44100,
    "synth_bpm": 100.0,
    "follow_bpm": False,
}

PULSE_RESULT = PulseSourcesResult(
    sources=[
        PulseSource("alsa_output.test.monitor", "Monitor of Test", True),
        PulseSource("alsa_input.mic", "Test Mic", False),
    ]
)


class TestAudioDeviceInput:
    def test_default_when_value_none(self, qapp):
        editor = AudioDeviceInput(None)
        assert editor.value() is None
        editor.deleteLater()
        qapp.processEvents()

    def test_keeps_configured_device(self, qapp):
        editor = AudioDeviceInput("alsa_output.test.monitor")
        assert editor.value() == "alsa_output.test.monitor"
        editor.deleteLater()
        qapp.processEvents()

    def test_empty_text_is_default(self, qapp):
        editor = AudioDeviceInput(None)
        editor._combo.setCurrentText("")
        assert editor.value() is None
        editor.deleteLater()
        qapp.processEvents()

    def test_refresh_fills_monitors_and_inputs(self, qapp, monkeypatch):
        editor = AudioDeviceInput(None)
        monkeypatch.setattr(
            "app.lib.util.async_task.AsyncTask.run",
            lambda self, pool=None: self._finish(PULSE_RESULT),
        )
        editor.refresh()
        qapp.processEvents()
        qapp.processEvents()
        data = [editor._combo.itemData(i) for i in range(editor._combo.count())]
        assert "alsa_output.test.monitor" in data
        assert "alsa_input.mic" in data
        # мониторы раньше микрофонов
        assert data.index("alsa_output.test.monitor") < data.index("alsa_input.mic")
        editor.deleteLater()
        qapp.processEvents()

    def test_refresh_problem_shows_hint(self, qapp, monkeypatch):
        editor = AudioDeviceInput(None)
        monkeypatch.setattr(
            "app.lib.util.async_task.AsyncTask.run",
            lambda self, pool=None: self._finish(
                PulseSourcesResult([], problem="pactl not found")
            ),
        )
        editor.refresh()
        qapp.processEvents()
        qapp.processEvents()
        assert "pactl not found" in editor._hint.text()
        assert editor._hint.isVisibleTo(editor)
        editor.deleteLater()
        qapp.processEvents()


class TestAudioStreamForm:
    def _dialog(self, qapp):
        dialog = ComponentEditDialog(dict(AUDIO_COMPONENT))
        dialog.show()
        qapp.processEvents()
        return dialog

    def test_form_edits_all_simple_fields(self, qapp):
        dialog = self._dialog(qapp)
        assert isinstance(dialog._editor_widgets["source"], QComboBox)
        assert dialog._editor_widgets["source"].currentData() == "pulse"
        assert dialog._editor_widgets["sensitivity"].value() == 1.5
        assert dialog._editor_widgets["sample_rate"].value() == 44100
        assert dialog._editor_widgets["follow_bpm"].isChecked() is False
        dialog.deleteLater()
        qapp.processEvents()

    def test_device_visible_for_pulse_only(self, qapp):
        dialog = self._dialog(qapp)
        device = dialog._editor_widgets["device"]
        source = dialog._editor_widgets["source"]
        assert device.isVisibleTo(dialog)
        source.setCurrentIndex(source.findData("synth"))
        qapp.processEvents()
        assert not device.isVisibleTo(dialog)
        source.setCurrentIndex(source.findData("pulse"))
        qapp.processEvents()
        assert device.isVisibleTo(dialog)
        dialog.deleteLater()
        qapp.processEvents()

    def test_device_visible_for_wasapi_and_relabeled(self, qapp):
        dialog = self._dialog(qapp)
        device = dialog._editor_widgets["device"]
        source = dialog._editor_widgets["source"]
        source.setCurrentIndex(source.findData("wasapi"))
        qapp.processEvents()
        assert device.isVisibleTo(dialog)
        assert device._source == "wasapi"
        assert "WASAPI" in device._refresh_button.toolTip()
        dialog.deleteLater()
        qapp.processEvents()

    def test_collect_roundtrip(self, qapp):
        dialog = self._dialog(qapp)
        dialog._name_edit.setText("audio")
        dialog._accept()
        result = dialog.result_component
        assert result["source"] == "pulse"
        assert result["device"] == "alsa_output.test.monitor"
        assert result["sensitivity"] == 1.5
        assert result["synth_bpm"] == 100.0
        dialog.deleteLater()
        qapp.processEvents()

    def test_device_none_when_default(self, qapp):
        dialog = self._dialog(qapp)
        device = dialog._editor_widgets["device"]
        device.set_value(None)
        dialog._name_edit.setText("audio")
        dialog._accept()
        assert dialog.result_component["device"] is None
        dialog.deleteLater()
        qapp.processEvents()
