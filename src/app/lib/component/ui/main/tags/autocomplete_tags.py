from typing import List

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QKeyEvent

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QCompleter,
    QLineEdit,
    QWidget,
)

from app.lib.i18n import _

from .flow_layout import FlowLayout
from .tag_capsule import TagCapsule


class AutoCompleteTagsWidget(QWidget):
    """Container frame wrapping tag capsules and the text input field together."""

    tags_changed: Signal = Signal(list)

    def __init__(
        self,
        tags_list: List[str] | None = None,
        suggestions: List[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.tags_list: List[str] = []
        self.suggestions: List[str] = suggestions or []
        self.container_layout: FlowLayout
        self.line_edit: QLineEdit
        self._selected_tag_index: int = -1
        self.init_ui()

        # Load pre-populated default values if provided

        if tags_list:
            for tag in tags_list:
                self.add_initial_tag(tag)

    def init_ui(self) -> None:

        self.container_layout = FlowLayout(self)
        self.container_layout.setContentsMargins(4, 4, 4, 4)

        self.line_edit = QLineEdit()
        self.line_edit.setPlaceholderText(_("Type a tag..."))
        self.line_edit.setFrame(False)
        self.line_edit.setMinimumWidth(100)
        self.line_edit.installEventFilter(self)

        self.update_completer()

        # Connect return pressed handling
        self.line_edit.returnPressed.connect(self.on_return_pressed)
        self.container_layout.addWidget(self.line_edit)

    def _get_tag_widgets(self) -> List[TagCapsule]:
        """Helper to get all active capsule widgets from layout sequentially."""
        widgets: List[TagCapsule] = []
        for i in range(self.container_layout.count()):
            item = self.container_layout.itemAt(i)
            if item:
                w = item.widget()
                if isinstance(w, TagCapsule):
                    widgets.append(w)
        return widgets

    def _clear_selection(self) -> None:
        """Resets layout choices if the user starts typing again."""
        tag_widgets = self._get_tag_widgets()
        for w in tag_widgets:
            w.set_selected(False)
        self._selected_tag_index = -1

    def _update_selection_visuals(self) -> None:
        tag_widgets = self._get_tag_widgets()
        for i, w in enumerate(tag_widgets):
            w.set_selected(i == self._selected_tag_index)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        # Handle Focus Out Event ---
        if obj is self.line_edit and event.type() == QEvent.Type.FocusOut:
            # Clear layout highlighted selections if the input box loses focus
            self._clear_selection()
            return False  # Let the default focus out event continue naturally

        if obj is self.line_edit and event.type() == QEvent.Type.KeyPress:
            # Check isinstance so Pylance and Mypy narrow the type to QKeyEvent
            if isinstance(event, QKeyEvent):
                cursor_pos = self.line_edit.cursorPosition()
                tag_widgets = self._get_tag_widgets()

                if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    text_to_commit = self.line_edit.text().strip()

                    # If there is no text, do NOT handle the event.
                    # Returning False lets the event bubble up to trigger the dialog's OK button.
                    if not text_to_commit:
                        return False

                    # If there is text, commit it and stop the event from closing the dialog.
                    self.commit_tag(text_to_commit)
                    return True

                # Handle Left Arrow Navigation ---
                elif event.key() == Qt.Key.Key_Left:
                    if cursor_pos == 0 and tag_widgets:
                        if self._selected_tag_index == -1:
                            self._selected_tag_index = len(tag_widgets) - 1
                        elif self._selected_tag_index > 0:
                            self._selected_tag_index -= 1
                        self._update_selection_visuals()
                        return True

                # Handle Right Arrow Navigation ---
                elif event.key() == Qt.Key.Key_Right:
                    if self._selected_tag_index != -1:
                        if self._selected_tag_index < len(tag_widgets) - 1:
                            self._selected_tag_index += 1
                            self._update_selection_visuals()
                        else:
                            self._clear_selection()
                        return True

                # Handle Deletions & Focus (Backspace / Delete) ---
                elif event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
                    # If nothing is selected and input is empty, enter tag focus mode
                    if (
                        not self.line_edit.text()
                        and self._selected_tag_index == -1
                        and tag_widgets
                    ):
                        # Highlight the very last tag instead of deleting it immediately
                        self._selected_tag_index = len(tag_widgets) - 1
                        self._update_selection_visuals()
                        return True

                    # If a tag is ALREADY selected, delete it
                    elif self._selected_tag_index != -1:
                        target_widget = tag_widgets[self._selected_tag_index]
                        target_widget.on_close_clicked()

                        # Adjust target index boundaries down post-deletion
                        if self._selected_tag_index >= len(tag_widgets) - 1:
                            self._selected_tag_index = (
                                len(tag_widgets) - 2 if len(tag_widgets) > 1 else -1
                            )

                        if self._selected_tag_index == -1:
                            self._clear_selection()
                        else:
                            # Delay briefly to let layout count reset smoothly
                            # before repainting highlights
                            QTimer.singleShot(0, self._update_selection_visuals)
                        return True

        return super().eventFilter(obj, event)

    def update_completer(self) -> None:
        """Rebinds auto-suggest logic using items not already assigned as text capsules."""
        remaining_choices: List[str] = [
            item for item in self.suggestions if item not in self.tags_list
        ]
        completer: QCompleter = QCompleter(remaining_choices, self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)

        # Safe binding via explicit inner method mapping
        completer.activated.connect(self.commit_tag)
        self.line_edit.setCompleter(completer)

    def on_return_pressed(self) -> None:
        """Helper redirection slot to avoid mismatched parameter counts in signals."""
        self.commit_tag(self.line_edit.text().strip())

    def commit_tag(self, text: str) -> None:
        """Validates input text and converts string targets into rendered pills."""
        if text and text not in self.tags_list:
            self.tags_list.append(text)

            capsule: TagCapsule = TagCapsule(text)
            capsule.removed.connect(self.trigger_remove_tag)

            # Place new tags before the line edit box safely
            self.container_layout.insertWidget(
                self.container_layout.count() - 1, capsule
            )
            # FIX: Defer clearing the input until after the QCompleter finishes its update cycle
            QTimer.singleShot(0, self.line_edit.clear)
            # self.line_edit.clear()
            self.update_completer()
            self.tags_changed.emit(self.tags_list)

            parent: QWidget | None = self.line_edit.parentWidget()
            if parent:
                parent.updateGeometry()
        else:
            # FIX: Defer clearing the input until after the QCompleter finishes its update cycle
            QTimer.singleShot(0, self.line_edit.clear)
            # self.line_edit.clear()

    def remove_tag(self, text: str) -> None:
        """Cleans internal storage index matrices upon removing elements."""
        if text in self.tags_list:
            self.tags_list.remove(text)
            # капсула обязана уйти из layout: remove_tag может быть вызван
            # и вне пути on_close_clicked (например, set_tags/программно)
            for w in self._get_tag_widgets():
                if w.text == text:
                    self.container_layout.removeWidget(w)
                    w.setParent(None)
                    w.deleteLater()
                    break
            self.update_completer()
            self.tags_changed.emit(self.tags_list)

            parent: QWidget | None = self.line_edit.parentWidget()
            if parent:
                parent.updateGeometry()

    def trigger_remove_tag(self, text: str) -> None:
        self.remove_tag(text=text)
        self.line_edit.setFocus()

    def set_tags(self, tags: List[str]) -> None:
        """Заменить весь список тегов (программное заполнение формы).

        В отличие от commit_tag/add_initial_tag не эмитит ``tags_changed``
        и снимает выделение: используется при смене слайда, когда внешние
        слушатели не должны считать это правкой пользователя.
        """
        for w in self._get_tag_widgets():
            self.container_layout.removeWidget(w)
            w.setParent(None)
            w.deleteLater()
        self.tags_list = []
        self._selected_tag_index = -1
        for tag in tags or []:
            self.add_initial_tag(tag.strip())

    def get_tags(self) -> List[str]:
        """Returns the current list of confirmed tags."""
        return self.tags_list

    def add_initial_tag(self, text: str) -> None:
        """Populate initial tags without clearing inputs or firing change loops."""
        text = text.strip()
        if text and text not in self.tags_list:
            self.tags_list.append(text)
            capsule: TagCapsule = TagCapsule(text)
            capsule.removed.connect(self.remove_tag)

            # Safe widget insert position right before the inline line_edit input
            self.container_layout.insertWidget(
                self.container_layout.count() - 1, capsule
            )
            self.update_completer()
