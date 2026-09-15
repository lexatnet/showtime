"""Тесты ScriptEditorWidget (этап 1: каркас + pygments-подсветка)."""

from src.app.lib.component.ui.config_editor.script_editor import (
    ScriptEditorWidget,
    tokenize_python,
)


def test_tokenize_python_returns_token_pairs():
    tokens = tokenize_python("var_x = 1\n")
    kinds = [k for k, _ in tokens]
    assert "Keyword" not in kinds
    assert ("Token.Name", "var_x") in tokens
    assert ("Token.Operator", "=") in tokens
    assert ("Token.Literal.Number.Integer", "1") in tokens


def test_tokenize_python_comment_and_string():
    tokens = tokenize_python("# hi\nvar_y = 'a'\n")
    assert ("Token.Comment.Single", "# hi") in tokens
    assert any(
        t == "Token.Literal.String.Single" and v == "a" for t, v in tokens
    )


def test_editor_shows_text(qapp):
    editor = ScriptEditorWidget()
    editor.setPlainText("var_x = 1\n")
    assert editor.toPlainText() == "var_x = 1\n"


def test_editor_applies_highlight_formats(qapp):
    """Подсветка реально применена: у блоков есть установленная формат-разметка."""
    editor = ScriptEditorWidget()
    editor.setPlainText("var_x = 1  # comment\n")
    doc = editor.document()
    # дожидаемся прохода QSyntaxHighlighter (он синхронный при setPlainText)
    highlighted = 0
    block = doc.firstBlock()
    while block.isValid():
        formats = block.layout().formats()
        if formats:
            highlighted += len(formats)
        block = block.next()
    assert highlighted > 0


def test_editor_line_number_area_exists(qapp):
    editor = ScriptEditorWidget()
    editor.setPlainText("a\nb\nc\n")
    assert editor.line_number_area_width() > 0
    assert editor._line_number_area.parent() is editor
