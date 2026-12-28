"""Тесты PathInput и kind="path" в FIELD_SPECS."""

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QFileDialog, QLineEdit

from app.lib.component.registry import FIELD_SPECS
from app.lib.component.ui.config_editor.component_form import ComponentEditDialog
from app.lib.component.ui.config_editor.path_input import (
    PATH_MODE_DIR,
    PATH_MODE_FILE,
    PathInput,
)


def test_path_input_roundtrip(qapp):
    widget = PathInput("slides", mode=PATH_MODE_DIR)
    assert widget.text() == "slides"
    widget.setText("other/slides")
    assert widget.text() == "other/slides"


def test_path_input_unknown_mode_raises(qapp):
    with pytest.raises(ValueError):
        PathInput("", mode="banana")


def test_path_input_dir_mode_uses_directory_dialog(qapp, monkeypatch):
    widget = PathInput("slides", mode=PATH_MODE_DIR)
    calls = {}

    def fake_dir(parent, caption, dir_path):
        calls["parent"] = parent
        calls["caption"] = caption
        calls["dir"] = dir_path
        return "/chosen/dir"

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(fake_dir))
    widget._browse()
    assert calls["dir"] == "slides"
    assert calls["parent"] is widget
    assert widget.text() == "/chosen/dir"


def test_path_input_file_mode_uses_open_file_dialog(qapp, monkeypatch):
    widget = PathInput("meta.json", mode=PATH_MODE_FILE, name_filter="JSON (*.json)")
    calls = {}

    def fake_file(parent, caption, dir_path, name_filter):
        calls["dir"] = dir_path
        calls["filter"] = name_filter
        return "/chosen/meta.json", "JSON (*.json)"

    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(fake_file))
    widget._browse()
    assert calls["dir"] == "meta.json"
    assert calls["filter"] == "JSON (*.json)"
    assert widget.text() == "/chosen/meta.json"


def test_path_input_cancel_keeps_value(qapp, monkeypatch):
    widget = PathInput("slides", mode=PATH_MODE_DIR)
    monkeypatch.setattr(
        QFileDialog, "getExistingDirectory", staticmethod(lambda *_: "")
    )
    widget._browse()
    assert widget.text() == "slides"


def test_field_specs_declare_path_kinds():
    folder = {spec.key: spec for spec in FIELD_SPECS["slides_source_folder"]}
    meta = {spec.key: spec for spec in FIELD_SPECS["metadata_json"]}
    assert folder["path"].kind == "path"
    assert folder["path"].path_mode == PATH_MODE_DIR
    assert meta["path"].kind == "path"
    assert meta["path"].path_mode == PATH_MODE_FILE
    assert meta["path"].path_filter == "JSON (*.json)"


def test_form_builds_path_editor_for_slides_source_folder(qapp):
    component = {
        "name": "src",
        "type": "slides_source_folder",
        "path": "slides",
        "slides_extensions": ["png", "jpg"],
    }
    dialog = ComponentEditDialog(component)
    editor = dialog._editor_widgets["path"]
    assert isinstance(editor, PathInput)
    assert editor.text() == "slides"
    # strlist остаётся обычным текстовым полем
    assert isinstance(dialog._editor_widgets["slides_extensions"], QLineEdit)


def test_form_builds_file_path_editor_for_metadata(qapp):
    component = {"name": "meta", "type": "metadata_json", "path": "meta.json"}
    dialog = ComponentEditDialog(component)
    editor = dialog._editor_widgets["path"]
    assert isinstance(editor, PathInput)
    assert editor.text() == "meta.json"


def test_form_accept_collects_path_string(qapp, monkeypatch):
    component = {
        "name": "src",
        "type": "slides_source_folder",
        "path": "slides",
        "slides_extensions": ["png"],
    }
    dialog = ComponentEditDialog(component)
    editor = dialog._editor_widgets["path"]
    assert isinstance(editor, PathInput)

    def fake_dir(_parent, _caption, _dir_path):
        return "/new/slides"

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(fake_dir))
    editor._browse()
    dialog._accept()
    assert dialog.result_component["path"] == "/new/slides"
    assert dialog.result_component["slides_extensions"] == ["png"]


# ------------------- C2: скрипты с диска (hooks, shortcuts) ----------------


def test_script_dialog_browse_switches_to_file_mode(qapp, monkeypatch):
    """«…» в inline-режиме: выбранный путь становится значением (режим файла)."""
    from app.lib.component.ui.config_editor.script_edit_dialog import (
        ScriptEditDialog,
    )

    dialog = ScriptEditDialog("on_recept_beat", "", ["log"])
    assert dialog._inline_radio.isChecked()

    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *_args, **_kw: ("/scripts/hook.py", "Python (*.py)")),
    )
    dialog._browse()
    assert dialog._file_radio.isChecked()
    assert dialog._path_edit.text() == "/scripts/hook.py"
    assert dialog.collect() == "/scripts/hook.py"


def test_script_dialog_browse_cancel_keeps_inline(qapp, monkeypatch):
    from app.lib.component.ui.config_editor.script_edit_dialog import (
        ScriptEditDialog,
    )

    dialog = ScriptEditDialog("on_recept_beat", "var_x = 1", ["log"])
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", staticmethod(lambda *_a, **_kw: ("", ""))
    )
    dialog._browse()
    assert dialog._inline_radio.isChecked()
    assert dialog.collect() == "var_x = 1"


def test_shortcuts_editor_pick_script(qapp, monkeypatch):
    from app.lib.component.ui.config_editor.shortcuts_editor import ShortcutsEditor

    editor = ShortcutsEditor([{"trigger": "F5", "action": "toggle_pause"}])
    editor._table.selectRow(0)
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        staticmethod(lambda *_a, **_kw: ("/scripts/jump.py", "Python (*.py)")),
    )
    editor._pick_script()
    item = editor._table.item(0, 1)
    assert item.text() == "/scripts/jump.py"
    combo = editor._table.cellWidget(0, 1)
    assert combo.currentData() == "(custom script)"
    assert editor.collect() == [{"trigger": "F5", "action": "/scripts/jump.py"}]


def test_shortcuts_editor_pick_script_cancel(qapp, monkeypatch):
    from app.lib.component.ui.config_editor.shortcuts_editor import ShortcutsEditor

    editor = ShortcutsEditor([{"trigger": "F5", "action": "toggle_pause"}])
    editor._table.selectRow(0)
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", staticmethod(lambda *_a, **_kw: ("", ""))
    )
    editor._pick_script()
    assert editor.collect() == [{"trigger": "F5", "action": "toggle_pause"}]
