import json
import os

import pytest

from app.lib.component.ui.config_editor.component_form import ComponentEditDialog
from app.lib.component.ui.config_editor.editor_window import ConfigEditorWindow
from app.lib.component.ui.config_editor.model import EditorModel

EXAMPLE = os.path.join(
    os.path.dirname(__file__), "..", "showtime-config.example.json"
)


@pytest.fixture
def model(qapp) -> EditorModel:
    with open(EXAMPLE, encoding="utf-8") as f:
        return EditorModel.from_config_data(json.load(f))


@pytest.fixture
def window(qapp, model):
    return ConfigEditorWindow(model)


def _find_dialog_for(window, name):
    """Подменяем exec, чтобы диалог применился без ручного клика."""
    captured = {}

    class FakeDialog:
        def __init__(self, component, parent=None):
            captured["component"] = dict(component)
            self.new_name = component["name"]
            self.result_component = dict(component)

        def exec(self):
            captured["component"]["bpm"] = 333.0
            self.result_component = captured["component"]
            return True

    return FakeDialog, captured


def test_update_component_replaces_fields(model):
    component = model.find_component("main-beats-stream")
    updated = dict(component)
    updated["bpm"] = 140.0
    model.update_component("main-beats-stream", updated)
    assert model.find_component("main-beats-stream")["bpm"] == 140.0


def test_update_component_keeps_name(model):
    component = model.find_component("main-beats-stream")
    updated = dict(component)
    updated["name"] = "spoiled-name"
    model.update_component("main-beats-stream", updated)
    assert model.find_component("main-beats-stream")["name"] == "main-beats-stream"


def test_update_component_unknown_raises(model):
    import pytest

    from app.lib.component.ui.config_editor.model import EditorModelError

    with pytest.raises(EditorModelError):
        model.update_component("ghost", {"type": "ui_main"})


def test_form_collects_and_updates(window, model, monkeypatch):
    from app.lib.component.ui.config_editor import component_form

    def fake_init(self, component, parent=None):
        self._component = dict(component)
        self._ctype = str(component.get("type", ""))
        self.new_name = component["name"]
        self.result_component = dict(component)
        self.result_component["bpm"] = 145.5

    monkeypatch.setattr(
        component_form.ComponentEditDialog, "__init__", fake_init
    )
    monkeypatch.setattr(
        component_form.ComponentEditDialog, "exec", lambda self: True
    )
    window.edit_component("main-beats-stream")
    assert model.find_component("main-beats-stream")["bpm"] == 145.5


def test_form_prefills_from_component(qapp):
    component = {
        "name": "src",
        "type": "slides_source_folder",
        "path": "slides",
        "slides_extensions": ["png", "jpg"],
    }
    dialog = ComponentEditDialog(component)
    from PySide6.QtWidgets import QSpinBox

    assert dialog._name_edit.text() == "src"
    path_editor = dialog._editor_widgets["path"]
    ext_editor = dialog._editor_widgets["slides_extensions"]
    assert path_editor.text() == "slides"
    assert ext_editor.text() == "png jpg"


def test_form_json_sections_roundtrip(qapp):
    component = {
        "name": "bs",
        "type": "beats_stream_timeline",
        "bpm": 120.0,
        "ticks_in_beat": 10,
        "patterns": {"p1": [1, 0]},
        "flow": ["p1"],
        "hooks": {},
    }
    dialog = ComponentEditDialog(component)
    # bpm в спинбоксе, patterns/flow/hooks — в специализированном редакторе
    assert dialog._editor_widgets["bpm"].value() == 120.0
    assert dialog._json_edit is None
    dialog._accept()
    assert dialog.result_component["patterns"]["p1"] == [1, 0]


def test_form_invalid_json_blocks_accept(qapp):
    component = {
        "name": "bs",
        "type": "beats_stream_timeline",
        "bpm": 120.0,
        "ticks_in_beat": 10,
        "patterns": {},
        "flow": [],
        "hooks": {},
        "custom_section": {"x": 1},
    }
    dialog = ComponentEditDialog(component)
    assert dialog._json_edit is not None
    dialog._json_edit.setPlainText("{ broken")
    dialog._accept()
    # accept заблокирован: диалог всё ещё видим, результата нет
    assert dialog.result() == 0


def test_menu_link_starts_drag(window, model):
    node = window.scene.node_for("main-ui")
    assert node is not None
    window.scene.start_link_by_name("main-ui")
    assert window.scene._link_source is node
    # завершение без цели — чистый откат
    window.scene._finish_link(None)
    assert window.scene._link_source is None


def test_form_uses_patterns_editor_for_beats(qapp):
    component = {
        "name": "bs",
        "type": "beats_stream_timeline",
        "bpm": 120.0,
        "ticks_in_beat": 10,
        "patterns": {"p1": [1, 0]},
        "flow": ["p1"],
        "hooks": {},
    }
    from app.lib.component.ui.config_editor.patterns_editor import (
        PatternsFlowEditor,
    )

    dialog = ComponentEditDialog(component)
    # patterns/flow/hooks редактируются таблицей, не JSON-секцией
    assert isinstance(dialog._patterns_editor, PatternsFlowEditor)
    assert dialog._json_edit is None
    table = dialog._patterns_editor._table
    assert table.rowCount() == 1
    assert table.item(0, 0).text() == "p1"
    assert table.item(0, 1).text() == "1 0"


def test_form_patterns_editor_roundtrip(qapp):
    component = {
        "name": "bs",
        "type": "beats_stream_timeline",
        "bpm": 120.0,
        "ticks_in_beat": 10,
        "patterns": {"p1": [1, 0]},
        "flow": ["p1"],
        "hooks": {},
    }
    dialog = ComponentEditDialog(component)
    editor = dialog._patterns_editor
    editor._table.item(0, 1).setText("1 0 1")
    dialog._accept()
    assert dialog.result_component["patterns"]["p1"] == [1, 0, 1]
    assert dialog.result_component["flow"] == ["p1"]


def test_form_patterns_editor_invalid_blocks_accept(qapp):
    component = {
        "name": "bs",
        "type": "beats_stream_timeline",
        "bpm": 120.0,
        "ticks_in_beat": 10,
        "patterns": {"p1": [1, 0]},
        "flow": ["p1"],
        "hooks": {},
    }
    dialog = ComponentEditDialog(component)
    dialog._patterns_editor._table.item(0, 1).setText("1 x")
    dialog._accept()
    # accept заблокирован из-за ошибки структуры паттерна
    assert dialog.result() == 0


def test_form_hooks_editor_for_slides_stream(qapp):
    component = {
        "name": "ss",
        "type": "slides_stream",
        "hooks": {"on_recept_beat": "/path/to/script.py"},
    }
    from app.lib.component.ui.config_editor.hooks_editor import HooksEditor

    dialog = ComponentEditDialog(component)
    assert isinstance(dialog._hooks_editor, HooksEditor)
    assert dialog._json_edit is None
    table = dialog._hooks_editor._table
    # три hook-события слайдстрима: метаданные, предсказание, приём бита
    assert table.rowCount() == 3
    assert table.item(0, 0).text() == "on_after_metadata_loaded"
    assert table.item(1, 0).text() == "on_prediction"
    assert table.item(2, 1).text() == "/path/to/script.py"
    dialog._accept()
    assert dialog.result_component["hooks"] == {
        "on_recept_beat": "/path/to/script.py"
    }


def test_form_hooks_editor_empty_values_dropped(qapp):
    component = {
        "name": "sf",
        "type": "slides_source_folder",
        "path": "slides",
        "hooks": {"on_load": ""},
    }
    dialog = ComponentEditDialog(component)
    assert dialog._hooks_editor is not None
    dialog._accept()
    assert dialog.result_component["hooks"] == {}


def test_form_react_to_field_for_slides_stream(qapp):
    """Форма слайдстрима показывает react_to и сохраняет список имён."""
    component = {
        "name": "ss",
        "type": "slides_stream",
        "hooks": {},
        "react_to": ["main-beats-stream"],
    }
    dialog = ComponentEditDialog(component)
    editor = dialog._editor_widgets["react_to"]
    assert editor.text() == "main-beats-stream"
    dialog._accept()
    assert dialog.result_component["react_to"] == ["main-beats-stream"]


def test_form_react_to_empty_means_all(qapp):
    """Пустое поле сохраняется как None (все источники), а не как []."""
    component = {"name": "ss", "type": "slides_stream", "hooks": {}}
    dialog = ComponentEditDialog(component)
    assert dialog._editor_widgets["react_to"].text() == ""
    dialog._accept()
    assert dialog.result_component["react_to"] is None


def test_form_ui_main_display_and_shortcuts_editors(qapp):
    component = {
        "name": "ui",
        "type": "ui_main",
        "main_window": {
            "display": {
                "scale_mode": "fit_blur_bg",
                "background_color": "#101010",
                "blur_radius": 12.0,
            },
            "shortcuts": [
                {"trigger": "Ctrl+F", "action": "toggle_fullscreen"}
            ],
        },
    }
    dialog = ComponentEditDialog(component)
    assert dialog._display_editor is not None
    assert dialog._shortcuts_editor is not None
    assert dialog._json_edit is None
    dialog._display_editor._blur_spin.setValue(25.0)
    dialog._shortcuts_editor._table.item(0, 0).setText("Ctrl+G")
    dialog._accept()
    main_window = dialog.result_component["main_window"]
    assert main_window["display"]["blur_radius"] == 25.0
    assert main_window["display"]["scale_mode"] == "fit_blur_bg"
    assert main_window["shortcuts"][0]["trigger"] == "Ctrl+G"
    assert main_window["shortcuts"][0]["action"] == "toggle_fullscreen"


def _offset_buttons(widget):
    """Кнопки трима по подписи (msgid)."""
    from PySide6.QtWidgets import QPushButton

    return {button.text(): button for button in widget.findChildren(QPushButton)}


def test_timeline_form_has_audio_sync_and_sync_offset(qapp):
    """Форма таймлайна: режим аудио-синхронизации и трим доезжают до диалога."""
    component = {
        "name": "bs",
        "type": "beats_stream_timeline",
        "bpm": 120.0,
        "ticks_in_beat": 10,
        "audio_sync": "phase",
        "sync_offset_ms": 7.5,
        "patterns": {"p1": [1, 0]},
        "flow": ["p1"],
        "hooks": {},
    }
    dialog = ComponentEditDialog(component)
    assert dialog._editor_widgets["audio_sync"].currentData() == "phase"
    offset = dialog._editor_widgets["sync_offset_ms"]
    assert offset.value() == 7.5

    buttons = _offset_buttons(offset)
    buttons["Late (+5 ms)"].click()
    assert offset.value() == 12.5
    buttons["Early (−5 ms)"].click()
    assert offset.value() == 7.5
    buttons["Reset 0"].click()
    assert offset.value() == 0.0

    dialog._accept()
    assert dialog.result_component["audio_sync"] == "phase"
    assert dialog.result_component["sync_offset_ms"] == 0.0


def test_timeline_form_defaults_audio_sync_off(qapp):
    """Старый конфиг без новых полей: форма показывает дефолты, а не пустоту."""
    component = {
        "name": "bs",
        "type": "beats_stream_timeline",
        "bpm": 120.0,
        "ticks_in_beat": 10,
        "patterns": {"p1": [1, 0]},
        "flow": ["p1"],
        "hooks": {},
    }
    dialog = ComponentEditDialog(component)
    dialog._accept()
    assert dialog.result_component["audio_sync"] == "off"
    assert dialog.result_component["sync_offset_ms"] == 0.0


def test_new_timeline_component_defaults_include_audio_sync():
    """Дефолты нового компонента в редакторе: поля синхронизации заведены."""
    from app.lib.component.ui.config_editor.dialogs import _DEFAULT_FIELDS

    defaults = _DEFAULT_FIELDS["beats_stream_timeline"]
    assert defaults["audio_sync"] == "off"
    assert defaults["sync_offset_ms"] == 0.0


# --------------------- tap_octave: таблица множителей ----------------------


def _timeline_component(**extra) -> dict:
    """Компонент битстрима с минимумом полей (плюс переданные сверху)."""
    component = {
        "name": "bs",
        "type": "beats_stream_timeline",
        "bpm": 120.0,
        "ticks_in_beat": 10,
        "patterns": {"p1": [1, 0]},
        "flow": ["p1"],
        "hooks": {},
    }
    component.update(extra)
    return component


def test_form_uses_tap_octave_editor_for_beats(qapp):
    """Множители редактируются таблицей, а не JSON-секцией."""
    from app.lib.component.ui.config_editor.tap_octave_editor import TapOctaveEditor

    dialog = ComponentEditDialog(
        _timeline_component(tap_octave={"1/2": 1.0, "1": 1.0, "2": 0.5})
    )
    assert isinstance(dialog._tap_octave_editor, TapOctaveEditor)
    assert dialog._json_edit is None
    table = dialog._tap_octave_editor._table
    assert table.rowCount() == 3
    assert table.item(0, 0).text() == "1/2"
    assert table.item(2, 1).text() == "0.5"

    dialog._accept()
    assert dialog.result_component["tap_octave"] == {"1": 1.0, "1/2": 1.0, "2": 0.5}


def test_tap_octave_editor_canonicalizes_and_sorts(qapp):
    """«2/4» и «1/2» — один уровень; ключи в каноне, строки по значению."""
    from app.lib.component.ui.config_editor.tap_octave_editor import TapOctaveEditor

    editor = TapOctaveEditor({"2/4": 2.0, "1": 1.0, "3": 0.5})
    collected = editor.collect()
    assert collected["error"] is None
    assert collected["tap_octave"] == {"1/2": 2.0, "1": 1.0, "3": 0.5}
    # строки отсортированы по значению дроби: 1/2, затем 1, затем 3
    assert list(collected["tap_octave"]) == ["1/2", "1", "3"]


@pytest.mark.parametrize(
    ("cell", "row", "text"),
    [
        ("0.5", 0, "0.5"),  # десятичная запись — не натуральная дробь
        ("1/0", 0, "1/0"),
        ("abc", 0, "abc"),
    ],
)
def test_tap_octave_editor_bad_fraction_blocks_accept(qapp, cell, row, text):
    """Кривой множитель блокирует применение формы и возвращает исходный dict."""
    dialog = ComponentEditDialog(_timeline_component(tap_octave={"1": 1.0, "2": 1.0}))
    table = dialog._tap_octave_editor._table
    table.item(row, 0).setText(cell)
    dialog._accept()
    assert dialog.result() == 0
    assert dialog._tap_octave_error is not None
    assert text in dialog._tap_octave_error


def test_tap_octave_editor_bad_weight_blocks_accept(qapp):
    """Вес 0/мусор блокирует применение: схема такое отвергает."""
    dialog = ComponentEditDialog(_timeline_component(tap_octave={"1": 1.0}))
    table = dialog._tap_octave_editor._table
    table.item(0, 1).setText("0")
    dialog._accept()
    assert dialog.result() == 0
    assert dialog._tap_octave_error is not None

    table.item(0, 1).setText("heavy")
    dialog._accept()
    assert dialog.result() == 0


def test_tap_octave_editor_requires_neutral_factor(qapp):
    """Без множителя 1 уровень тапа некому закрепить — accept заблокирован."""
    dialog = ComponentEditDialog(_timeline_component(tap_octave={"1": 1.0, "2": 1.0}))
    table = dialog._tap_octave_editor._table
    dialog._tap_octave_editor._remove_row()  # текущей строки нет — ничего не снято
    table.setCurrentCell(0, 0)
    dialog._tap_octave_editor._remove_row()
    dialog._accept()
    assert dialog.result() == 0
    assert "1" in dialog._tap_octave_error


def test_tap_octave_editor_empty_blocks_accept(qapp):
    """Пустая таблица множителей — ошибка (набор без единого уровня)."""
    from app.lib.component.ui.config_editor.tap_octave_editor import TapOctaveEditor

    editor = TapOctaveEditor({"1": 1.0})
    editor._table.setCurrentCell(0, 0)
    editor._remove_row()
    collected = editor.collect()
    assert collected["error"] is not None
    assert collected["tap_octave"] == {"1": 1.0}


def test_form_tap_octave_defaults_when_absent(qapp):
    """Старый конфиг без tap_octave: форма показывает дефолтный набор."""
    from app.lib.dto.component.beats_stream.timeline.config import TAP_OCTAVE_DEFAULT

    dialog = ComponentEditDialog(_timeline_component())
    table = dialog._tap_octave_editor._table
    assert table.rowCount() == len(TAP_OCTAVE_DEFAULT)
    dialog._accept()
    assert dialog.result_component["tap_octave"] == TAP_OCTAVE_DEFAULT

    # сохранённый компонент проходит схему конфига
    from app.lib.config.component.schema import ComponentConfigSchema
    from app.lib.dto.component.beats_stream.timeline.config import (
        TimelineBeatsStreamComponentConfig,
    )

    loaded = ComponentConfigSchema().load(dialog.result_component)
    assert isinstance(loaded, TimelineBeatsStreamComponentConfig)
    assert loaded.tap_octave["1"] == 1.0


def test_tap_octave_absent_from_json_section(qapp):
    """tap_octave не дублируется в JSON-секции, даже если было в конфиге."""
    dialog = ComponentEditDialog(
        _timeline_component(tap_octave={"1": 1.0}, custom_section={"x": 1})
    )
    assert dialog._json_edit is not None
    json_sections = json.loads(dialog._json_edit.toPlainText())
    assert "tap_octave" not in json_sections
    assert json_sections["custom_section"] == {"x": 1}
    dialog._accept()
    assert dialog.result_component["custom_section"] == {"x": 1}
    assert dialog.result_component["tap_octave"] == {"1": 1.0}


def test_tap_band_stays_in_json_section(qapp):
    """tap_band — обычное поле JSON-секции рядом с bpm_min/bpm_max."""
    dialog = ComponentEditDialog(
        _timeline_component(tap_band=0.2, bpm_min=50.0, bpm_max=180.0)
    )
    assert dialog._json_edit is not None
    json_sections = json.loads(dialog._json_edit.toPlainText())
    assert json_sections["tap_band"] == 0.2
    dialog._accept()
    assert dialog.result_component["tap_band"] == 0.2


def test_new_timeline_defaults_include_tap_octave():
    """Дефолты нового компонента в редакторе: набор множителей и полоса."""
    from app.lib.component.ui.config_editor.dialogs import _DEFAULT_FIELDS
    from app.lib.dto.component.beats_stream.timeline.config import TAP_OCTAVE_DEFAULT

    defaults = _DEFAULT_FIELDS["beats_stream_timeline"]
    assert defaults["tap_octave"] == TAP_OCTAVE_DEFAULT
    assert defaults["tap_band"] == 0.10


def test_form_ui_main_extra_main_window_keys_preserved(qapp):
    component = {
        "name": "ui",
        "type": "ui_main",
        "main_window": {
            "overlay": {"widgets": []},
            "display": {"scale_mode": "fit"},
        },
    }
    dialog = ComponentEditDialog(component)
    assert dialog._json_edit is not None  # overlay остаётся в JSON-секции
    dialog._accept()
    main_window = dialog.result_component["main_window"]
    assert main_window["overlay"] == {"widgets": []}
    assert main_window["display"]["scale_mode"] == "fit"
