"""ScriptEditorWidget: редактор hook-скриптов (QPlainTextEdit + подсветка).

Этапы 1–3 плана «Редактор hook-скриптов в UI» (docs/dev/_todo.md):
номера строк (LineNumberArea), подсветка Python через pygments
(QSyntaxHighlighter), автодополнение по белым спискам песочницы,
live-валидация (ast.parse + ast_guard) с debounce и волнистой линией.
Qt-free части вынесены: script_completion.py, script_validation.py.
"""

import re
from typing import Callable

# pylint: disable-next=no-name-in-module
from pygments import lex
from pygments.lexers.python import PythonLexer
from pygments.token import (
    Comment,
    Keyword,
    Name,
    Number,
    Operator,
    String,
    Token,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QRect, QSize, QStringListModel, Qt, QTimer

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QColor,
    QFont,
    QPainter,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QCompleter,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

from app.lib.component.ui.config_editor.script_completion import (
    candidates_for_prefix,
    word_prefix_at,
)
from app.lib.component.ui.config_editor.script_validation import (
    validate_script_source,
)
from app.ui import tokens as design_tokens

# Палитра подсветки — из дизайн-токенов (тёмная тема): производные от
# bg/input и текстовых ролей; специфичные роли синтаксиса — акценты темы.
_TOKEN_COLORS: dict[object, str] = {
    Keyword: "#c792ea",
    Keyword.Constant: "#c792ea",
    Name: design_tokens.color("text_primary"),
    Name.Builtin: design_tokens.color("accent_base"),
    Number: design_tokens.color("warning_base"),
    Operator: design_tokens.color("accent_hover"),
    Comment: design_tokens.color("text_secondary"),
    String: design_tokens.color("success_base"),
    Token.Text: design_tokens.color("text_primary"),
    Token.Punctuation: design_tokens.color("text_primary"),
    Token.Error: design_tokens.color("danger_base"),
}


def _color_for(token_type: object) -> str:
    """Точный тип токена, затем ближайший родитель в pygments-иерархии."""
    ttype = token_type
    while ttype is not None and ttype not in _TOKEN_COLORS:
        ttype = ttype.parent  # type: ignore[attr-defined]
    return _TOKEN_COLORS.get(ttype, "#d4d4d4")


def tokenize_python(source: str) -> list[tuple[str, str]]:
    """Qt-free разбор текста на (тип токена, текст) — для юнит-тестов."""
    lexer = PythonLexer()
    return [
        (str(tok_type), value)
        for tok_type, value in lex(source, lexer)
        if value.strip()
    ]


class _PygmentsHighlighter(QSyntaxHighlighter):
    """Один проход pygments-лексера на блок текста."""

    def __init__(self, document) -> None:
        super().__init__(document)
        self._lexer = PythonLexer()
        self._formats: dict[str, QTextCharFormat] = {}

    def _format(self, token_type: object) -> QTextCharFormat:
        color = _color_for(token_type)
        fmt = self._formats.get(color)
        if fmt is None:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            self._formats[color] = fmt
        return fmt

    def highlightBlock(self, text: str) -> None:  # noqa: N802 (Qt API)
        offset = 0
        for tok_type, value in lex(text, self._lexer):
            length = len(value)
            if length:
                self.setFormat(offset, length, self._format(tok_type))
            offset += length


class ScriptEditorWidget(QPlainTextEdit):
    """Редактор текста hook-скрипта: номера строк + подсветка + автодополнение."""

    def __init__(self, context_names: list[str] | None = None, parent=None) -> None:
        super().__init__(parent)
        self._context_names: list[str] = list(context_names or [])
        font = QFont("monospace")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(10)
        self.setFont(font)
        self.setStyleSheet(
            "QPlainTextEdit { background-color: "
            + design_tokens.color("bg_input")
            + "; color: "
            + design_tokens.color("text_primary")
            + "; border: 1px solid "
            + design_tokens.color("border_subtle")
            + "; }"
        )
        self._line_number_area = _LineNumberArea(self)
        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self._update_line_number_area_width(0)
        self._highlighter = _PygmentsHighlighter(self.document())
        self._completer: QCompleter | None = None
        self._setup_completer()
        # --- live-валидация (этап 3) ---
        self._error: str | None = None
        self._error_line: int = -1
        self._underline_cursor: QTextCursor | None = None
        self._validation_timer: QTimer | None = None
        self._setup_validation()
        self._status_callback: Callable[[str | None], None] | None = None

    # --- live-валидация (этап 3) -----------------------------------------

    DEBOUNCE_MS = 300

    def _setup_validation(self) -> None:
        self._validation_timer = QTimer(self)
        self._validation_timer.setSingleShot(True)
        self._validation_timer.setInterval(self.DEBOUNCE_MS)
        self._validation_timer.timeout.connect(self._run_validation)
        self.textChanged.connect(self._on_text_changed)

    def _on_text_changed(self) -> None:
        if self._validation_timer is not None:
            self._validation_timer.start()

    def _run_validation(self) -> None:
        text = self.toPlainText()
        error = validate_script_source(text)
        old_error = self._error
        self._error = error
        self._error_line = -1
        if error is not None:
            match = re.match(r"^\D*(\d+)", error)
            if match:
                self._error_line = int(match.group(1))
        if old_error != self._error:
            self.highlight_error(self._error_line)
        if self._status_callback is not None:
            self._status_callback(self._error)

    def highlight_error(self, line: int) -> None:
        """Красная волнистая линия на строке (или сброс при line < 1)."""
        block = self.document().findBlockByNumber(line - 1) if line >= 1 else None
        if block is not None and block.isValid():
            cursor = QTextCursor(block)
            cursor.movePosition(
                QTextCursor.MoveOperation.EndOfBlock,
                QTextCursor.MoveMode.KeepAnchor,
            )
            self._underline_cursor = cursor
            selection = QTextEdit.ExtraSelection()
            selection.cursor = cursor
            selection.format = QTextCharFormat()
            selection.format.setUnderlineStyle(
                QTextCharFormat.UnderlineStyle.WaveUnderline
            )
            selection.format.setUnderlineColor(
                QColor(design_tokens.color("danger_base"))
            )
            self.setExtraSelections([selection])
        else:
            self._underline_cursor = None
            self.setExtraSelections([])

    def validation_error(self) -> str | None:
        """Текст текущей ошибки валидации (None — скрипт валиден)."""
        return self._error

    def set_status_callback(
        self, callback: Callable[[str | None], None] | None
    ) -> None:
        """Колбэк со статусом валидации (текст ошибки или None)."""
        self._status_callback = callback
        if callback is not None:
            callback(self._error)

    def validate_now(self) -> str | None:
        """Принудительная валидация без debounce; возвращает статус."""
        self._run_validation()
        return self._error

    # --- автодополнение (этап 2) ----------------------------------------

    def _setup_completer(self) -> None:
        completer = QCompleter(self)
        completer.setWidget(self)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        model = QStringListModel(self)
        completer.setModel(model)
        completer.activated.connect(self._insert_completion)
        self._completer = completer

    def set_context_names(self, names: list[str]) -> None:
        """Обновить белые имена контекста (зависят от типа компонента)."""
        self._context_names = list(names)

    def _insert_completion(self, completion: str) -> None:
        cursor = self.textCursor()
        extra = len(completion) - len(self._completion_prefix())
        if extra <= 0:
            return
        cursor.movePosition(
            QTextCursor.MoveOperation.Left,
            QTextCursor.MoveMode.KeepAnchor,
            len(self._completion_prefix()),
        )
        cursor.insertText(completion[-extra:])
        self.setTextCursor(cursor)

    def _completion_prefix(self) -> str:
        return word_prefix_at(self.toPlainText(), self.textCursor().position())

    def maybe_show_completions(self) -> bool:
        """Показать popup, если под курсором есть префикс с кандидатами.

        Возвращает True, если popup показан.
        """
        completer = self._completer
        if completer is None:
            return False
        prefix = self._completion_prefix()
        if len(prefix) < 2:
            return False
        candidates = candidates_for_prefix(
            prefix, self._context_names, self.toPlainText()
        )
        if not candidates:
            return False
        model = completer.model()
        if isinstance(model, QStringListModel):
            model.setStringList(candidates)
        completer.setCompletionPrefix(prefix)
        popup = completer.popup()
        if popup is not None:
            popup_rect = self.cursorRect()
            scroll_bar = popup.verticalScrollBar()
            popup_rect.setWidth(
                popup.sizeHintForColumn(0)
                + (scroll_bar.sizeHint().width() if scroll_bar is not None else 0)
            )
            completer.complete(popup_rect)
        return True

    def completer(self) -> QCompleter | None:
        return self._completer

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        completer = self._completer
        popup = completer.popup() if completer is not None else None
        if popup is not None and popup.isVisible():
            # навигация по popup: отдаём клавиши комплишену
            if event.key() in (
                Qt.Key.Key_Enter,
                Qt.Key.Key_Return,
                Qt.Key.Key_Escape,
                Qt.Key.Key_Tab,
                Qt.Key.Key_Backtab,
            ):
                event.ignore()
                return
        if (
            completer is not None
            and event.key() == Qt.Key.Key_Space
            and event.modifiers() == Qt.KeyboardModifier.ControlModifier
        ):
            self.maybe_show_completions()
            return
        super().keyPressEvent(event)
        self.maybe_show_completions()

    # --- номера строк ---------------------------------------------------

    def line_number_area_width(self) -> int:
        digits = max(1, len(str(max(1, self.blockCount()))))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_line_number_area_width(self, _count: int) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(
                0, rect.y(), self._line_number_area.width(), rect.height()
            )
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width(0)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(
            QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height())
        )

    def paint_line_numbers(self, event) -> None:
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), QColor(design_tokens.color("bg_surface")))
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = round(
            self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        )
        bottom = top + round(self.blockBoundingRect(block).height())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.setPen(QColor(design_tokens.color("text_secondary")))
                painter.drawText(
                    0,
                    top,
                    self._line_number_area.width() - 6,
                    self.fontMetrics().height(),
                    Qt.AlignmentFlag.AlignRight,
                    str(block_number + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_number += 1


class _LineNumberArea(QWidget):
    def __init__(self, editor: ScriptEditorWidget) -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        self._editor.paint_line_numbers(event)


__all__ = [
    "ScriptEditorWidget",
    "tokenize_python",
]
