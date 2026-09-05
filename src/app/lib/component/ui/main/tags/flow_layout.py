import logging
from typing import List, Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QRect, QSize, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QHBoxLayout, QLayout, QLayoutItem, QWidget, QWidgetItem


class FlowLayout(QLayout):
    """Custom layout that wraps widgets onto new lines when space runs out or max width is hit."""

    def __init__(
        self, parent: Optional[QWidget] = None, max_width: Optional[int] = None
    ):
        super().__init__(parent)
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(6)
        self._items: List[QLayoutItem] = []
        self._max_width: Optional[int] = max_width

    def __del__(self) -> None:
        del self._items

    # --- Required QLayout structural overrides ---
    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> Optional[QLayoutItem]:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> Optional[QLayoutItem]:
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def insertWidget(self, index: int, widget: QWidget) -> None:
        item = QWidgetItem(widget)

        if index < 0 or index >= len(self._items):
            self.addItem(item)  # Use addItem to append to our tracking list
            self.addChildWidget(widget)
        else:
            self._items.insert(index, item)
            self.addChildWidget(widget)
            self.invalidate()

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation.Horizontal

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        # Enforce maximum width constraint on height calculations
        if self._max_width is not None:
            width = min(width, self._max_width)
        return self._do_layout(QRect(0, 0, width, 0), apply_geometry=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        # Enforce maximum width constraint during actual placement
        if self._max_width is not None and rect.width() > self._max_width:
            rect.setWidth(self._max_width)
        self._do_layout(rect, apply_geometry=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(
            margins.left() + margins.right(), margins.top() + margins.bottom()
        )
        if self._max_width is not None:
            size.setWidth(min(size.width(), self._max_width))
        return size

    # --- Core Geometry and Wrap Engine ---
    def _do_layout(self, rect: QRect, apply_geometry: bool) -> int:
        margins = self.contentsMargins()
        x = rect.x() + margins.left()
        y = rect.y() + margins.top()
        line_height = 0
        spacing = self.spacing()
        right_boundary = rect.right() - margins.right()

        for item in self._items:
            # Check if layout item or its C++ wrapper underneath is destroyed
            try:
                widget = item.widget()
            except RuntimeError:
                # Catch Pyside6 runtime errors if underlying C++ object is dead
                self._items.remove(item)
                continue

            if widget and not widget.isHidden():
                size_hint = item.sizeHint()
                next_x = x + size_hint.width() + spacing

                # Wrap to next line if width exceeded
                if next_x - spacing > right_boundary and x > rect.x() + margins.left():
                    x = rect.x() + margins.left()
                    y += line_height + spacing
                    line_height = 0

                if apply_geometry:
                    widget.setGeometry(
                        QRect(x, y, size_hint.width(), size_hint.height())
                    )

                x += size_hint.width() + spacing
                line_height = max(line_height, size_hint.height())

        return y + line_height + margins.bottom() - rect.y()
