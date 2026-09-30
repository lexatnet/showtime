# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Signal

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QPainter, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class TagCapsule(QWidget):
    """An individual tag widget featuring text and a close button with native rounded corners."""

    removed = Signal(str)

    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.text: str = text
        self.label: QLabel
        self.close_btn: QPushButton
        self._selected: bool = False
        self.init_ui()

    def init_ui(self):
        # Prevent the background from clipping sharp corners
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(6)

        # Tag label
        self.label = QLabel(self.text)

        # Close button
        self.close_btn = QPushButton("×")
        self.close_btn.setFixedSize(16, 16)
        self.close_btn.setFlat(True)
        # уводим крестик из-под глобальных правил QPushButton
        # (min-width 72px / padding растягивают его в широкий блок)
        self.close_btn.setProperty("class", "tag-close")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.on_close_clicked)

        layout.addWidget(self.label)
        layout.addWidget(self.close_btn)

    def set_selected(self, selected: bool) -> None:
        """Toggle visual selection indicator."""
        if self._selected != selected:
            self._selected = selected
            self.update()  # Trigger clean native repaint

    def is_selected(self) -> bool:
        return self._selected

    def paintEvent(self, event):
        """Draws a smooth rounded rectangle using the system theme colors."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Pull native palette colors for an organic look
        palette = self.palette()
        border_color = palette.color(QPalette.ColorRole.Mid)  # System outline

        if self._selected:
            bg_color = palette.color(QPalette.ColorRole.Highlight)
            text_color = palette.color(QPalette.ColorRole.HighlightedText)
        else:
            bg_color = palette.color(QPalette.ColorRole.Button)
            text_color = palette.color(QPalette.ColorRole.WindowText)

        # Set brush and pen properties
        painter.setBrush(bg_color)
        painter.setPen(border_color)

        # Draw the capsule bounding box (x, y, width, height, x_radius, y_radius)
        # Offset by 1px so the border lines up inside the widget box perfectly
        rect = self.rect().adjusted(0, 0, -1, -1)
        painter.drawRoundedRect(rect, 6.0, 6.0)
        painter.end()

        # Apply the matching native color directly to child text outputs
        # This completely replaces the old .setStyleSheet() calls
        child_palette = self.label.palette()
        child_palette.setColor(QPalette.ColorRole.WindowText, text_color)
        child_palette.setColor(QPalette.ColorRole.ButtonText, text_color)

        self.label.setPalette(child_palette)
        self.close_btn.setPalette(child_palette)

        super().paintEvent(event)

    def on_close_clicked(self):
        self.removed.emit(self.text)
        self.deleteLater()
