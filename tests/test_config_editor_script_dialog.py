"""Тесты интеграции редактора скриптов (этап 4): диалог, HooksEditor, accept.

Диалоги мокаются (exec), чтобы pytest не зависал — паттерн проекта.
"""

import pytest

from app.lib.component.slides_stream.base.api import BaseSlidesStreamAPI
from app.lib.component.ui.config_editor.component_form import ComponentEditDialog
from app.lib.component.ui.config_editor.hooks_editor import HooksEditor
from app.lib.component.ui.config_editor.script_context_names import (
    SLIDES_STREAM_CONTEXT_NAMES,
    context_names_for,
)
from app.lib.component.ui.config_editor.script_edit_dialog import ScriptEditDialog
from tests.test_slides_stream_api import FakeComponent, FakeLogger

# ---------------------------------------------------------------------
# имена контекста

def test_context_names_match_runtime_static_context():
    """Белые имена = ключи _build_static_context рантайма (+load_from_context)."""
    api = BaseSlidesStreamAPI(
        component=FakeComponent(), logger=FakeLogger(), params={}
    )
    runtime_names = {"load_from_context", *api._static_context.keys()}  # noqa: SLF001
    assert set(SLIDES_STREAM_CONTEXT_NAMES) == runtime_names


def test_context_names_include_history_and_facts_helpers():
    """Хелперы фактов и истории доступны автодополнению редактора."""
    for name in ("fact", "recent_shows", "current_index", "set_current_slide"):
        assert name in SLIDES_STREAM_CONTEXT_NAMES


def test_context_names_for_unknown_type_empty():
    assert context_names_for("monitor_logger") == []


# ---------------------------------------------------------------------
# ScriptEditDialog (exec мокается)

def test_dialog_inline_collect(monkeypatch, qapp):
    monkeypatch.setattr(ScriptEditDialog, "exec", lambda self: 1)
    dialog = ScriptEditDialog("on_recept_beat", "", ["log"])
    dialog._inline_radio.setChecked(True)
    dialog._editor.setPlainText("var_x = 1\n")
    dialog._accept()
    assert dialog.result() == 1
    assert dialog.collect() == "var_x = 1"


def test_dialog_blocks_invalid_inline(monkeypatch, qapp):
    monkeypatch.setattr(ScriptEditDialog, "exec", lambda self: 0)
    dialog = ScriptEditDialog("on_recept_beat", "", ["log"])
    dialog._editor.setPlainText("import os\n")
    dialog._accept()  # ошибка — accept() не вызван
    assert dialog.result() == 0
    assert dialog.collect() == ""  # НЕ вернул невалидный текст как значение


def test_dialog_file_mode_passthrough(monkeypatch, qapp):
    monkeypatch.setattr(ScriptEditDialog, "exec", lambda self: 1)
    dialog = ScriptEditDialog("on_load", "scripts/my_hook.py", [])
    assert dialog._file_radio.isChecked()
    dialog._accept()
    assert dialog.collect() == "scripts/my_hook.py"


def test_dialog_file_mode_detection(monkeypatch, qapp, tmp_path):
    py_file = tmp_path / "hook.py"
    py_file.write_text("var_x = 1\n", encoding="utf-8")
    monkeypatch.setattr(ScriptEditDialog, "exec", lambda self: 1)
    dialog = ScriptEditDialog("on_load", str(py_file), [])
    assert dialog._file_radio.isChecked()
    dialog._load_file()
    assert "var_x" in dialog._editor.toPlainText()


# ---------------------------------------------------------------------
# HooksEditor: кнопка/двойной клик открывают диалог (exec мокается)

def test_hooks_editor_edit_via_dialog(monkeypatch, qapp):
    opened: list[str] = []

    class FakeDialog:
        DialogCode = ScriptEditDialog.DialogCode

        def __init__(self, hook_name, value="", context_names=None, parent=None):
            opened.append(hook_name)
            self._result_value = "var_ok = 1"

        def exec(self):
            return ScriptEditDialog.DialogCode.Accepted

        def collect(self):
            return self._result_value

    monkeypatch.setattr(
        "app.lib.component.ui.config_editor.hooks_editor.ScriptEditDialog",
        FakeDialog,
    )
    editor = HooksEditor(
        ["on_recept_beat"],
        {},
        component_type="slides_stream",
    )
    editor._table.selectRow(0)
    editor._edit_current()
    assert opened == ["on_recept_beat"]
    assert editor.collect() == {"on_recept_beat": "var_ok = 1"}


def test_hooks_editor_has_script_error(qapp):
    editor = HooksEditor(
        ["on_recept_beat"],
        {"on_recept_beat": "import os\n"},
        component_type="slides_stream",
    )
    assert editor.has_script_error() is True
    editor2 = HooksEditor(
        ["on_recept_beat"],
        {"on_recept_beat": "var_x = 1\n"},
        component_type="slides_stream",
    )
    assert editor2.has_script_error() is False
    # путь к .py не проверяется live
    editor3 = HooksEditor(
        ["on_load"],
        {"on_load": "hooks/my_hook.py"},
        component_type="slides_source_folder",
    )
    assert editor3.has_script_error() is False


def test_hooks_editor_clear_resets_status(qapp):
    editor = HooksEditor(
        ["on_recept_beat"],
        {"on_recept_beat": "import os\n"},
        component_type="slides_stream",
    )
    editor._refresh_status()
    assert editor._status_label.text()
    editor._table.selectRow(0)
    editor._clear_current()
    assert editor.has_script_error() is False
    assert editor.collect() == {}


# ---------------------------------------------------------------------
# ComponentEditDialog: невалидный hooks блокирует accept

SLIDES_STREAM_COMPONENT = {
    "name": "stream1",
    "type": "slides_stream",
    "hooks": {"on_recept_beat": "var_x = 1"},
}


def test_component_dialog_accept_valid_hooks(qapp):
    dialog = ComponentEditDialog(dict(SLIDES_STREAM_COMPONENT))
    dialog._name_edit.setText("stream1")
    dialog._accept()
    assert dialog.result() == 1
    assert dialog.result_component["hooks"] == {"on_recept_beat": "var_x = 1"}


def test_component_dialog_blocks_invalid_hooks(qapp):
    component = dict(SLIDES_STREAM_COMPONENT)
    component["hooks"] = {"on_recept_beat": "import os"}
    dialog = ComponentEditDialog(component)
    dialog._name_edit.setText("stream1")
    dialog._accept()  # должен вернуться молча — result() == 0
    assert dialog.result() == 0
    assert dialog.result_component == {}
