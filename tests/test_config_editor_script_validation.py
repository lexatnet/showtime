"""Тесты live-валидации hook-скриптов (этап 3)."""

from PySide6.QtCore import QTimer

from app.lib.component.ui.config_editor.script_editor import ScriptEditorWidget
from app.lib.component.ui.config_editor.script_validation import (
    validate_script_source,
)


def test_empty_script_valid():
    assert validate_script_source("") is None
    assert validate_script_source("   \n  ") is None


def test_valid_script():
    assert validate_script_source("var_x = 1\nif var_x:\n    pass\n") is None


def test_syntax_error_reports_line():
    error = validate_script_source("var_x = 1\nvar_y = = 2\n")
    assert error is not None
    assert "Строка 2" in error
    assert "синтаксическая ошибка" in error


def test_forbidden_import():
    error = validate_script_source("import os\n")
    assert error is not None
    assert "Запрещено песочницей" in error


def test_forbidden_attribute():
    error = validate_script_source("var_x = 1\nvar_y = var_x.real\n")
    assert error is not None
    assert "Запрещено песочницей" in error


def test_editor_runs_validation_on_change(qapp):
    editor = ScriptEditorWidget()
    editor.setPlainText("import os\n")
    # debounce: ошибка не сразу, после таймера — есть
    assert editor.validation_error() is None
    timer = QTimer()
    timer.setSingleShot(True)
    timer.setInterval(450)
    results = []
    timer.timeout.connect(lambda: results.append(editor.validation_error()))
    timer.start()
    while not results:
        qapp.processEvents()
    assert results[0] is not None
    assert "import" in results[0] or "Запрещено" in results[0]


def test_editor_clears_error_after_fix(qapp):
    editor = ScriptEditorWidget()
    editor.setPlainText("import os\n")
    editor.validate_now()
    assert editor.validation_error() is not None
    editor.setPlainText("var_x = 1\n")
    editor.validate_now()
    assert editor.validation_error() is None


def test_editor_status_callback(qapp):
    editor = ScriptEditorWidget()
    seen: list[str | None] = []
    editor.set_status_callback(seen.append)  # type: ignore[arg-type]
    editor.setPlainText("x.y\n")
    editor.validate_now()
    assert seen[-1] is not None


def test_editor_error_underline_selection(qapp):
    editor = ScriptEditorWidget()
    editor.setPlainText("var_x = 1\nvar_y = var_x.real\n")
    editor.validate_now()
    assert editor.extraSelections(), "волнистая линия не установлена"
    editor.setPlainText("var_x = 1\n")
    editor.validate_now()
    assert editor.extraSelections() == []
