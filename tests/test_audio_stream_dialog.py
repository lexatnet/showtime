"""Qt-тест диалогов audio_stream (приёмка этапа 4)."""

import pytest

from app.lib.component.ui.config_editor.component_form import ComponentEditDialog
from app.lib.component.ui.config_editor.dialogs import AddComponentDialog

pytest.importorskip("aubio")


def test_add_component_dialog_audio_stream_defaults(qapp):
    """AddComponentDialog применяет дефолты _DEFAULT_FIELDS для audio_stream."""
    dialog = AddComponentDialog()
    # выбираем тип audio_stream
    index = dialog._type_combo.findData("audio_stream")
    assert index >= 0, "audio_stream отсутствует в списке типов"
    dialog._type_combo.setCurrentIndex(index)
    dialog._name_edit.setText("audio1")
    dialog._accept()
    assert dialog.result() == 1
    component = dialog.component
    assert component["type"] == "audio_stream"
    assert component["name"] == "audio1"
    # дефолты из _DEFAULT_FIELDS
    assert component["sensitivity"] == 1.0
    assert component["source"] == "synth"
    assert component["synth_bpm"] == 120.0
    assert component["beats_per_pattern"] == 4
    assert component["sample_rate"] == 44100
    assert component["follow_bpm"] is False


def test_component_edit_dialog_audio_stream_roundtrip(qapp):
    """Edit-диалог: существующие значения читаются и собираются обратно.

    Поля, не покрытые FIELD_SPECS (sensitivity и пр.), сохраняются в
    JSON-секции «как есть» и возвращаются в result_component.
    """
    dialog = ComponentEditDialog(
        {
            "name": "audio1",
            "type": "audio_stream",
            "sensitivity": 2.0,
            "synth_bpm": 140.0,
        }
    )
    dialog._name_edit.setText("audio1")
    dialog._accept()
    assert dialog.result() == 1
    component = dialog.result_component
    # чувствительность не в FIELD_SPECS → уходит в JSON-секцию без изменений
    assert component["sensitivity"] == 2.0
    assert component["synth_bpm"] == 140.0


def test_component_edit_dialog_audio_stream_invalid_json_blocks(qapp):
    """Невалидная JSON-секция блокирует accept (существующий механизм)."""
    dialog = ComponentEditDialog(
        {"name": "audio1", "type": "audio_stream", "custom_section": {"a": 1}}
    )
    dialog._name_edit.setText("audio1")
    dialog._json_edit.setPlainText("{broken json")
    dialog._accept()
    assert dialog.result() == 0
    assert dialog.result_component == {}
