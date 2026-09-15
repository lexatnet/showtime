"""Тесты автодополнения hook-скриптов (этап 2, Qt-free ядро + QCompleter)."""

from src.app.lib.component.ui.config_editor.script_completion import (
    candidates_for_prefix,
    extract_var_names,
    word_prefix_at,
)
from src.app.lib.component.ui.config_editor.script_editor import ScriptEditorWidget


def test_word_prefix_at_middle_of_word():
    text = "var_beat_c"
    assert word_prefix_at(text, 6) == "var_be"


def test_word_prefix_at_word_end():
    text = "return var_x"
    assert word_prefix_at(text, len(text)) == "var_x"


def test_word_prefix_at_boundary_starts_new_word():
    text = "var_x ="
    # курсор сразу после '=' — префикса нет
    assert word_prefix_at(text, len(text)) == ""


def test_word_prefix_empty_cases():
    assert word_prefix_at("", 0) == ""
    # позиция 0 — слева нет символов, префикс пуст
    assert word_prefix_at("abc", 0) == ""
    assert word_prefix_at("abc", 3) == "abc"
    assert word_prefix_at("abc", 10) == ""


def test_extract_var_names():
    text = "var_a = 1\nif var_a > var_b:\n    pass\n"
    assert extract_var_names(text) == {"var_a", "var_b"}


def test_candidates_context_first_and_case_insensitive():
    result = candidates_for_prefix(
        "sl", ["slides", "slide_count", "beat"], "var_x = 1\n"
    )
    assert result == ["slides", "slide_count"]


def test_candidates_include_var_names_from_document():
    result = candidates_for_prefix(
        "var_", ["beat"], "var_beat_n = 1\nvar_x = 2\n"
    )
    assert result == ["var_beat_n", "var_x"]


def test_candidates_include_keywords():
    result = candidates_for_prefix("tr", [], "")
    assert result == ["True"]


def test_candidates_dedupe_and_no_empty_prefix():
    assert candidates_for_prefix("", ["beat"], "") == []
    # "b" матчит только имена, начинающиеся с b; var_b — нет
    result = candidates_for_prefix("b", ["beat", "beat"], "var_b = 1\n")
    assert result == ["beat"]
    result = candidates_for_prefix("var_b", ["beat"], "var_b = 1\n")
    assert result == ["var_b"]


def test_editor_completer_popup(qapp):
    editor = ScriptEditorWidget(context_names=["slides", "beat"])
    editor.setPlainText("sli")
    cursor = editor.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    editor.setTextCursor(cursor)
    assert editor.maybe_show_completions() is True
    assert editor.completer().completionCount() == 1
    assert editor.completer().currentCompletion() == "slides"
