"""Узел компонента в графе редактора: блок с заголовком и меню "⋯"."""

from typing import TYPE_CHECKING

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QRectF, Qt, Signal

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPainter, QPen

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGraphicsDropShadowEffect,
    QGraphicsItem,
    QGraphicsObject,
    QMenu,
)

from app.lib.i18n import _
from app.ui import tokens as design_tokens

WIDTH = 170
HEIGHT = 54
HEADER = 22

# цвет акцента по типу компонента
TYPE_COLORS: dict[str, str] = {
    "slides_source_folder": "#4d7fd6",
    "slides_stream": "#4da66d",
    "beats_stream_timeline": "#d69b4d",
    "audio_stream": "#d65f8d",
    "ui_main": "#b05fd0",
    "monitor_logger": "#8a8a8a",
    "metadata_json": "#d0d05f",
}

if TYPE_CHECKING:
    from .scene import EditorScene


class ComponentNode(QGraphicsObject):
    """Блок компонента на сцене. Перетаскивается мышью."""

    menu_edit_requested = Signal(str)
    menu_remove_requested = Signal(str)
    menu_link_requested = Signal(str)
    position_changed = Signal()

    def __init__(self, name: str, ctype: str, parent=None) -> None:
        super().__init__(parent)
        self._name = name
        self._type = ctype
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self._hovered = False
        self._menu_button_rect: QRectF | None = None
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(12)
        shadow.setOffset(2, 2)
        self.setGraphicsEffect(shadow)

    # ------------------------------------------------------------------

    @property
    def name(self) -> str:
        return self._name

    def update_name(self, name: str) -> None:
        self._name = name

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, WIDTH, HEIGHT)

    def paint(
        self, painter: QPainter, option, widget=None
    ) -> None:  # pylint: disable=unused-argument
        rect = self.boundingRect()
        color = QColor(TYPE_COLORS.get(self._type, "#666666"))
        if self.isSelected():
            painter.setPen(QPen(Qt.GlobalColor.white, 2))
        else:
            painter.setPen(QPen(color, 1))
        painter.setBrush(QColor(design_tokens.color("bg_surface")))
        painter.drawRoundedRect(rect, 6, 6)
        # полоса-акцент типа
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(0, 0, 6, HEIGHT), 3, 3)
        # заголовок: имя
        painter.setPen(QColor(design_tokens.color("text_primary")))
        f = painter.font()
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(
            QRectF(12, 0, WIDTH - 40, HEADER),
            Qt.AlignmentFlag.AlignVCenter,
            self._name,
        )
        # тип
        f.setBold(False)
        painter.setFont(f)
        painter.setPen(QColor(design_tokens.color("text_secondary")))
        painter.drawText(
            QRectF(12, HEADER, WIDTH - 16, HEIGHT - HEADER),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._type,
        )
        # кнопка "⋯" в правом верхнем углу
        self._menu_button_rect = QRectF(WIDTH - 30, 4, 24, HEADER - 4)
        if self._hovered:
            painter.setBrush(QColor(design_tokens.color("bg_surface_alt")))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(self._menu_button_rect, 4, 4)
        painter.setPen(QColor(design_tokens.color("text_primary")))
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(
            self._menu_button_rect,
            Qt.AlignmentFlag.AlignCenter,
            "⋯",
        )

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.position_changed.emit()
        return super().itemChange(change, value)

    def hoverEnterEvent(self, event) -> None:
        self._hovered = True
        self.update()

    def hoverLeaveEvent(self, event) -> None:
        self._hovered = False
        self.update()

    def _open_menu(self, screen_pos) -> None:
        """Открыть меню компонента в экранных координатах клика."""
        menu = QMenu()
        menu.addAction(_("Edit…"), lambda: self.menu_edit_requested.emit(self._name))
        menu.addAction(
            _("Link with…"), lambda: self.menu_link_requested.emit(self._name)
        )
        menu.addSeparator()
        menu.addAction(_("Delete"), lambda: self.menu_remove_requested.emit(self._name))
        menu.exec(screen_pos)

    def mousePressEvent(self, event) -> None:
        if (
            self._menu_button_rect is not None
            and self._menu_button_rect.contains(event.pos())
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self._open_menu(event.screenPos())
            event.accept()
            return
        super().mousePressEvent(event)


__all__ = [
    "ComponentNode",
    "TYPE_COLORS",
    "WIDTH",
    "HEIGHT",
]
