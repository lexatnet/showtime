import logging
from pprint import pprint
from typing import List

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Signal

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QKeyEvent, QPainter, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .autocomplete_tags import AutoCompleteTagsWidget


class TagsInputDialog(QDialog):
    """A pop-up modal dialog box containing the autocomplete tags widget."""

    def __init__(
        self,
        title: str,
        label_text: str,
        tags_list: List[str] = [],
        suggestions: List[str] = [],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)

        layout: QVBoxLayout = QVBoxLayout(self)

        # Dialog informational instruction label
        self.label: QLabel = QLabel(label_text)
        layout.addWidget(self.label)

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)

        # --- FIX 2: Allow the scroll area layout itself to expand vertically inside the dialog ---
        scroll_area.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        # The embedded dynamic tags widget
        self.tags_widget: AutoCompleteTagsWidget = AutoCompleteTagsWidget(
            tags_list=tags_list, suggestions=suggestions
        )
        scroll_area.setWidget(self.tags_widget)
        layout.addWidget(scroll_area)
        scroll_area.setWidget(self.tags_widget)

        # Standard OK / Cancel dialog buttons
        self.button_box: QDialogButtonBox = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)

    def get_selected_tags(self) -> List[str]:
        """Public getter method to access choices after a successful accept execution."""
        return self.tags_widget.get_tags()

    # def keyPressEvent(self, event: QKeyEvent) -> None:
    #     """Intercepts keyboard Enter presses to prevent premature dialog closing."""
    #     if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
    #         # Check if the user is currently typing inside our tags input field
    #         pprint(f"self.tags_widget.line_edit.hasFocus(){self.tags_widget.line_edit.hasFocus()}")
    #         if self.tags_widget.line_edit.hasFocus():
    #             remaining_text: str = self.tags_widget.line_edit.text().strip()

    #             pprint(f"remaining_text({remaining_text})")
    #             if remaining_text:
    #                 # Commit the text into a tag pill
    #                 self.tags_widget.commit_tag(remaining_text)
    #                 # Mark the event as handled so the dialog doesn't close
    #                 event.accept()
    #                 return

    #     # Fallback to default dialog behavior (e.g., closing on empty enter or closing via Esc)
    #     super().keyPressEvent(event)

    # def accept(self) -> None:
    #     """Intercepts the OK action to ensure uncommitted text isn't lost or closed prematurely."""
    #     # Check if the internal text entry field contains characters
    #     remaining_text: str = self.tags_widget.line_edit.text().strip()

    #     if remaining_text:
    #         # Commit the remaining text straight into a tag capsule
    #         self.tags_widget.commit_tag(remaining_text)

    #         # Intentionally return without calling super().accept()
    #         # This prevents the window frame from closing out
    #         return

    #     # If the text box is entirely empty, safely proceed with standard exit procedures
    #     super().accept()
