from typing import List

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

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
        tags_list: List[str] | None = None,
        suggestions: List[str] | None = None,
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
