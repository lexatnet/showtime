"""Сцена редактора: узлы компонентов + рёбра связей."""

from typing import Callable

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QGraphicsScene

from app.lib.component.ui.config_editor.model import EditorModel

from .edge import ConnectionEdge
from .node import HEIGHT, WIDTH, ComponentNode

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPen

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QGraphicsLineItem


class EditorScene(QGraphicsScene):
    """Граф компонентов: синхронизируется с EditorModel."""

    def __init__(self, model: EditorModel, parent=None) -> None:
        super().__init__(parent)
        self.model = model
        self._nodes: dict[str, ComponentNode] = {}
        self._edges: list[ConnectionEdge] = []
        self._link_source: ComponentNode | None = None
        self._rubber_line: QGraphicsLineItem | None = None
        self.link_created: Callable[[str, str], None] | None = None
        self.edge_action: Callable[[object, str], None] | None = None
        self.rebuild()

    # ------------------------------------------------------------------

    def rebuild(self) -> None:
        for edge in self._edges:
            self.removeItem(edge)
        self._edges.clear()
        for name in list(self._nodes):
            self.removeItem(self._nodes.pop(name))

        names = self.model.component_names()
        for i, name in enumerate(names):
            ctype = self.model.component_type(name) or "?"
            node = ComponentNode(name, ctype)
            # сохранённая позиция блока, иначе раскладка: колонка по 6 узлов
            saved = self.model.node_pos(name)
            if saved is not None:
                node.setPos(saved.get("x", 0), saved.get("y", 0))
            else:
                col, row = divmod(i, 6)
                node.setPos(col * (WIDTH + 80), row * (HEIGHT + 40))
            node.position_changed.connect(self._on_position_changed)
            node.menu_edit_requested.connect(self.edit_component)
            node.menu_remove_requested.connect(self.remove_component)
            node.menu_link_requested.connect(self.start_link_by_name)
            self.addItem(node)
            self._nodes[name] = node

        for source, target, _protocols in self.model.links():
            source_node = self._nodes.get(source)
            target_node = self._nodes.get(target)
            if source_node is None or target_node is None:
                continue
            edge = ConnectionEdge(source_node, target_node)
            self.addItem(edge)
            self._edges.append(edge)
        self._update_edges()

    def node_for(self, name: str) -> ComponentNode | None:
        return self._nodes.get(name)

    # ----------------------------- слоты -------------------------------

    def _window(self):
        """Окно ConfigEditorWindow, владеющее сценой (None — автономный scene)."""
        for view in self.views():
            window = view.window()
            if window is not None and hasattr(window, "edit_component"):
                return window  # type: ignore[return-value]
        return None

    def edit_component(self, name: str) -> None:
        window = self._window()
        if window is not None:
            window.edit_component(name)

    def remove_component(self, name: str) -> None:
        window = self._window()
        if window is not None:
            window.remove_component(name)

    def _update_edges(self) -> None:
        for edge in self._edges:
            edge.update_path()

    def _on_position_changed(self) -> None:
        """Блок перемещён: обновить рёбра и запомнить позицию в модели."""
        sender = self.sender()
        if isinstance(sender, ComponentNode):
            self.model.set_node_pos(sender.name, sender.pos().x(), sender.pos().y())
        self._update_edges()

    # ------------------- создание связи перетаскиванием -----------------

    def start_link(self, source: ComponentNode) -> None:
        """Войти в режим протягивания связи от узла."""
        self._link_source = source
        pen = QPen(QColor(120, 180, 255), 2, Qt.PenStyle.DashLine)
        self._rubber_line = self.addLine(0, 0, 0, 0, pen)
        self._rubber_line.setZValue(10)

    def start_link_by_name(self, name: str) -> None:
        node = self._nodes.get(name)
        if node is not None:
            self.start_link(node)

    def _finish_link(self, target: ComponentNode | None) -> None:
        if self._rubber_line is not None:
            self.removeItem(self._rubber_line)
            self._rubber_line = None
        source, self._link_source = self._link_source, None
        if source is None or target is None or target is source:
            return
        if self.link_created is not None:
            self.link_created(source.name, target.name)

    def mousePressEvent(self, event) -> None:
        if self._link_source is not None:
            target = None
            for item in self.items(event.scenePos()):
                if isinstance(item, ComponentNode):
                    target = item
                    break
            if target is not None:
                self._finish_link(target)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._link_source is not None and self._rubber_line is not None:
            self._rubber_line.setLine(
                self._link_source.mapToScene(
                    self._link_source.boundingRect().center()
                ).x(),
                self._link_source.mapToScene(
                    self._link_source.boundingRect().center()
                ).y(),
                event.scenePos().x(),
                event.scenePos().y(),
            )
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._link_source is not None:
            target = None
            for item in self.items(event.scenePos()):
                if isinstance(item, ComponentNode):
                    target = item
                    break
            self._finish_link(target)
            event.accept()
            return
        super().mouseReleaseEvent(event)


__all__ = [
    "EditorScene",
    "WIDTH",
    "HEIGHT",
]
