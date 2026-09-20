"""Док-панель «Раскладка» в config_editor (этап L2a, юзкейсы UC1-UC13).

Дерево зон оверлея выбранного main-ui компонента поверх Qt-free
OverlayEditorModel. Контекстные и программные операции: split (UC4),
вставка секций (UC5), переименование (UC6), удаление поддерева (UC7),
добавление виджета (UC10). «Применить» (UC13) сериализует DTO обратно
в сырой JSON компонента модели редактора (roundtrip через схему).
"""

import logging
from functools import partial
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QMimeData, Qt  # pylint: disable=no-name-in-module
from PySide6.QtWidgets import (  # pylint: disable=no-name-in-module
    QDockWidget,
    QHBoxLayout,
    QInputDialog,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.lib.component.ui.config_editor.model import EditorModel
from app.lib.component.ui.main.overlay_editor import OverlayEditorModel
from app.lib.dto.component.ui.main.config import MainUIWidgetType
from app.lib.i18n import _

logger = logging.getLogger(__name__)

_UI_MAIN_TYPE = "ui_main"
_WIDGET_MIME = "application/x-showtime-layout-widget"
_ROLE_AREA = Qt.ItemDataRole.UserRole
_ROLE_WIDGET = Qt.ItemDataRole.UserRole + 1


class _LayoutTree(QTreeWidget):
    """Дерево панели: drag виджета-листа на зону перемещает виджет (UC11)."""

    def __init__(self, panel: "LayoutPanel") -> None:
        super().__init__()
        self._panel = panel
        self.setHeaderLabels([_("Zone / widget"), _("Type")])
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setDragDropMode(QTreeWidget.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def mimeData(self, items):  # noqa: N802  pylint: disable=no-self-use
        data = QMimeData()
        for item in items:
            widget_type = item.data(0, _ROLE_WIDGET)
            if widget_type:
                data.setData(
                    _WIDGET_MIME,
                    self._panel.widget_mime_payload(MainUIWidgetType(widget_type)),
                )
                break
        return data

    def dropEvent(self, event) -> None:  # noqa: N802
        payload = event.mimeData().data(_WIDGET_MIME)
        widget_type = self._panel.widget_type_from_mime(bytes(payload))
        if widget_type is not None:
            item = self.itemAt(event.position().toPoint())
            area = item.data(0, _ROLE_AREA) if item is not None else None
            if area:
                self._panel.move_widget_guarded(widget_type, area)
                event.acceptProposedAction()
                return
        super().dropEvent(event)


def _drop_none(value: Any) -> Any:
    """Рекурсивно убрать None (повторяет ComponentConfigSchema._drop_none)."""
    if isinstance(value, dict):
        return {k: _drop_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_drop_none(v) for v in value]
    return value


class LayoutPanel(QDockWidget):
    """Панель дерева зон раскладки main-ui компонента."""

    def __init__(self, model: EditorModel, parent=None) -> None:
        super().__init__(_("Layout"), parent)
        self.model = model
        self.setObjectName("layout_panel")
        self.confirm_removals = True
        self.confirm_props = True
        self.overlay_model: Optional[OverlayEditorModel] = None
        self._component: Optional[Dict[str, Any]] = None
        self._clipboard: Optional[Dict[str, List[str]]] = None
        self._clipboard_area: Optional[Any] = None
        self._clipboard_widgets: List[Tuple[MainUIWidgetType, str]] = []
        self._removed_widgets: List[MainUIWidgetType] = []

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(4, 4, 4, 4)

        self._tree = _LayoutTree(self)
        # pylint: disable-next=no-member
        self._tree.customContextMenuRequested.connect(self._context_menu)
        self._tree.itemEntered.connect(
            self._on_tree_item_entered
        )  # pylint: disable=no-member
        self._tree.viewport().setMouseTracking(True)

        from .layout_field import LayoutField

        self.field = LayoutField(self)

        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QStackedWidget

        self._stacked = QStackedWidget()
        self._stacked.addWidget(self._tree)
        self._stacked.addWidget(self.field)
        root.addWidget(self._stacked)

        from PySide6.QtWidgets import QToolButton  # pylint: disable=no-name-in-module

        switcher = QHBoxLayout()
        self._tree_button = QToolButton()
        self._tree_button.setText(_("Tree"))
        self._tree_button.setCheckable(True)
        self._tree_button.setChecked(True)
        self._tree_button.clicked.connect(self.show_tree)  # pylint: disable=no-member
        self._field_button = QToolButton()
        self._field_button.setText(_("Field"))
        self._field_button.setCheckable(True)
        self._field_button.clicked.connect(self.show_field)  # pylint: disable=no-member
        switcher.addWidget(self._tree_button)
        switcher.addWidget(self._field_button)
        switcher.addStretch(1)
        root.addLayout(switcher)

        buttons = QHBoxLayout()
        self._apply_button = QPushButton(_("Apply"))
        self._apply_button.setEnabled(False)
        self._apply_button.clicked.connect(self.apply)  # pylint: disable=no-member
        buttons.addWidget(self._apply_button)
        buttons.addStretch(1)
        root.addLayout(buttons)

        self.setWidget(content)
        self.reload()

    # --------------------------- загрузка ---------------------------

    def _find_ui_main(self) -> Optional[Dict[str, Any]]:
        for component in self.model.components:
            if component.get("type") == _UI_MAIN_TYPE:
                return component
        return None

    def reload(self) -> None:
        """Перечитать оверлей из модели компонента и перестроить дерево."""
        self._component = self._find_ui_main()
        self.overlay_model = None
        self._tree.clear()
        if self._component is None:
            self._apply_button.setEnabled(False)
            return
        raw = (self._component.get("main_window") or {}).get("overlay")
        if not raw:
            self._apply_button.setEnabled(False)
            return
        from app.lib.config.component.ui.main.schema import (
            MainUIMainWindowOverlayConfigSchema,
        )

        overlay = MainUIMainWindowOverlayConfigSchema().load(raw)
        self.overlay_model = OverlayEditorModel(overlay)
        self._apply_button.setEnabled(False)
        self.populate()

    # --------------------------- дерево ---------------------------

    @staticmethod
    def _area_label(area: Any) -> str:
        return area.name if area.name else _("(unnamed)")

    def populate(self) -> None:
        self._tree.clear()
        if self.overlay_model is None:
            return
        for area in self.overlay_model.overlay.layout.areas or []:
            self._add_area_item(area)
        self._tree.expandAll()

    def _add_area_item(
        self, area: Any, parent: Optional[QTreeWidgetItem] = None
    ) -> QTreeWidgetItem:
        item = QTreeWidgetItem([self._area_label(area), self._layout_kind(area)])
        item.setData(0, Qt.ItemDataRole.UserRole, area.name)
        if parent is None:
            self._tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        for widget in self._widgets_in(area.name):
            child = QTreeWidgetItem([widget.type.value, _("widget")])
            child.setData(0, _ROLE_AREA, area.name)
            child.setData(0, _ROLE_WIDGET, widget.type.value)
            item.addChild(child)
        if area.layout is not None and area.layout.areas:
            for child_area in area.layout.areas:
                self._add_area_item(child_area, item)
        return item

    @staticmethod
    def _layout_kind(area: Any) -> str:
        if area.layout is None:
            return ""
        cls = type(area.layout).__name__
        return {
            "MainUIVBoxLayoutConfig": "vbox",
            "MainUIHBoxLayoutConfig": "hbox",
            "MainUIGridLayoutConfig": "grid",
        }.get(cls, cls)

    def _widgets_in(self, area_name: str) -> List[Any]:
        if self.overlay_model is None:
            return []
        return [w for w in self.overlay_model.overlay.widgets if w.area == area_name]

    def area_names(self) -> List[str]:
        if self.overlay_model is None:
            return []
        return self.overlay_model.area_names()

    def widget_places(self) -> Dict[MainUIWidgetType, str]:
        if self.overlay_model is None:
            return {}
        return {w.type: w.area for w in self.overlay_model.overlay.widgets}

    # --------------------------- операции ---------------------------

    def _require_model(self) -> OverlayEditorModel:
        if self.overlay_model is None:
            raise RuntimeError("LayoutPanel: overlay not loaded")
        return self.overlay_model

    def _after_change(self) -> None:
        self._apply_button.setEnabled(True)
        self.populate()
        self.field.rebuild()

    # ----------------------- дерево / поле (UC9) -----------------------

    def show_tree(self) -> None:
        """Показать страницу дерева (переключатель Дерево/Поле)."""
        self._stacked.setCurrentWidget(self._tree)
        self._tree_button.setChecked(True)
        self._field_button.setChecked(False)

    def show_field(self) -> None:
        """Показать визуальное поле (пересборка геометрии)."""
        self.field.rebuild()
        self._stacked.setCurrentWidget(self.field)
        self._field_button.setChecked(True)
        self._tree_button.setChecked(False)

    def on_zone_hover(self, name: Optional[str]) -> None:
        """Hover зоны на поле → подсветка узла дерева (UC9)."""
        if name is None:
            self.field.highlight(None)
            return
        self.field.highlight(name)
        matches = self._tree.findItems(
            name, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive, 0
        )
        if matches:
            self._tree.setCurrentItem(matches[0])

    def _on_tree_item_entered(self, item, _column: int) -> None:
        """Hover узла дерева → подсветка зоны на поле (UC9)."""
        self.on_tree_hover(item.data(0, _ROLE_AREA))

    def on_tree_hover(self, name: Optional[str]) -> None:
        """Hover узла дерева → подсветка зоны на поле (UC9)."""
        self.field.highlight(name)

    def split_area(self, name: str, mode: str) -> None:
        """Разделить зону (UC4): horizontal / vertical / table."""
        self._require_model().split_section(name, mode)
        self._after_change()

    def insert_area(self, name: str, position: str) -> str:
        """Вставить соседнюю секцию (UC5); вернуть имя новой."""
        new_name = self._require_model().insert_section(name, position)
        self._after_change()
        return new_name

    def add_grid_row(self, name: str) -> str:
        new_name = self._require_model().add_grid_row(name)
        self._after_change()
        return new_name

    def add_grid_column(self, name: str) -> str:
        new_name = self._require_model().add_grid_column(name)
        self._after_change()
        return new_name

    def rename_area(self, old_name: str, new_name: str) -> None:
        """Переименовать зону (UC6, ссылки виджетов обновляются)."""
        self._require_model().rename_section(old_name, new_name)
        self._after_change()

    def remove_area(self, name: str) -> List[MainUIWidgetType]:
        """Удалить поддерево (UC7); вернуть изъятые типы виджетов."""
        model = self._require_model()
        subtree = model.subtree_names(name)
        placed = [w.type.value for w in model.overlay.widgets if w.area in set(subtree)]
        if placed and self.confirm_removals:
            answer = QMessageBox.question(
                self,
                _("Delete zone"),
                _(
                    "Zones {} contain widgets: {}. Delete them together with "
                    "the zones?"
                ).format(", ".join(subtree), ", ".join(placed)),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return []
        removed = model.remove_subtree(name)
        self._after_change()
        return removed

    def add_widget(self, widget_type: MainUIWidgetType, area: str) -> None:
        """Добавить виджет в зону (UC10, дубликат типа запрещён)."""
        self._require_model().add_widget(widget_type, area)
        self._after_change()

    # --------------------------- свойства узла (UC8) ---------------------------

    def node_props(self, name: str) -> Dict[str, Any]:
        """Текущие свойства зоны: имя, тип раскладки, alignment, direction."""
        return self._require_model().area_props(name)

    def set_node_alignment(self, name: str, values: List[str]) -> None:
        """Alignment зоны (UC8) через ядро."""
        from app.lib.dto.component.ui.main.config import MainUIAlignment

        model = self._require_model()
        model.set_alignment(name, [MainUIAlignment(value) for value in values])
        self._after_change()

    def set_node_direction(self, name: str, value: str) -> None:
        """Direction зоны (UC8): VDirection/HDirection по значению enum."""
        from app.lib.dto.component.ui.main.config import (
            MainUIHDirection,
            MainUIVDirection,
        )

        model = self._require_model()
        try:
            direction: Any = MainUIVDirection(value)
        except ValueError:
            direction = MainUIHDirection(value)
        model.set_direction(name, direction)
        self._after_change()

    def open_props_dialog(self, name: str) -> None:
        """Модальная форма свойств узла (UC8): имя/alignment/direction."""
        # pylint: disable-next=no-name-in-module
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout

        props = self.node_props(name)
        dialog = QDialog(self)
        dialog.setWindowTitle(_("Zone properties «{}»").format(name))
        form = QFormLayout(dialog)

        name_edit = QComboBox()
        name_edit.setEditable(True)
        name_edit.setCurrentText(name)
        form.addRow(_("Name:"), name_edit)

        alignment_edit = QComboBox()
        alignment_edit.setEditable(True)
        alignment_edit.setCurrentText(",".join(props["alignment"]))
        form.addRow("Alignment:", alignment_edit)

        direction_edit = QComboBox()
        direction_edit.addItem("")
        from app.lib.dto.component.ui.main.config import (
            MainUIHDirection,
            MainUIVDirection,
        )

        for direction in list(MainUIVDirection) + list(MainUIHDirection):
            direction_edit.addItem(direction.value)
        if props["direction"]:
            direction_edit.setCurrentText(props["direction"])
        form.addRow("Direction:", direction_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)  # pylint: disable=no-member
        buttons.rejected.connect(dialog.reject)  # pylint: disable=no-member
        form.addRow(buttons)

        if self.confirm_props and not dialog.exec():
            return
        try:
            if name_edit.currentText() != name:
                self.rename_area(name, name_edit.currentText())
                name = name_edit.currentText()
            if direction_edit.currentText() != (props["direction"] or ""):
                self.set_node_direction(name, direction_edit.currentText())
            if alignment_edit.currentText().replace(" ", "") != ",".join(
                props["alignment"]
            ):
                values = [
                    v for v in alignment_edit.currentText().split(",") if v.strip()
                ]
                self.set_node_alignment(name, values)
        except Exception as error:  # pylint: disable=broad-exception-caught
            QMessageBox.warning(self, _("Layout error"), str(error))

    # --------------------------- DnD / буфер (UC11, UC12) ---------------------------

    def move_widget(self, widget_type: MainUIWidgetType, target_area: str) -> None:
        """Переместить виджет в другую зону (UC11)."""
        self._require_model().move_widget(widget_type, target_area)
        self._after_change()

    def move_widget_guarded(
        self, widget_type: MainUIWidgetType, target_area: str
    ) -> None:
        """move_widget с показом ошибки (вызывается из дерева при DnD)."""
        self._guarded(self.move_widget, widget_type, target_area)

    @staticmethod
    def widget_mime_payload(widget_type: MainUIWidgetType) -> bytes:
        """Полезная нагрузка перетаскиваемого виджета (UC11)."""
        return f"showtime/widget:{widget_type.value}".encode()

    @staticmethod
    def widget_type_from_mime(payload: bytes) -> Optional[MainUIWidgetType]:
        """Разбор MIME-нагрузки; None — чужие/битые данные."""
        prefix = "showtime/widget:"
        if not payload or not payload.startswith(prefix.encode()):
            return None
        try:
            return MainUIWidgetType(payload[len(prefix) :].decode())
        except ValueError:
            return None

    def cut_subtree(self, name: str) -> List[str]:
        """Вырезать поддерево в буфер панели (UC12): полная структура."""
        model = self._require_model()
        names = model.subtree_names(name)
        area, widgets = model.extract_subtree(name)
        self._clipboard_area = area
        self._clipboard_widgets = widgets
        self._removed_widgets = [widget for widget, _ in widgets]
        self._after_change()
        return names

    def paste_subtree(self, target_area: str) -> str:
        """Вставить поддерево из буфера (UC12); вернуть имя новой зоны.

        Структура восстанавливается целиком; коллизии имён получают
        уникальные суффиксы, виджеты возвращаются на свои зоны.
        """
        if self._clipboard_area is None:
            raise RuntimeError("clipboard is empty")
        model = self._require_model()
        new_name = model.insert_subtree(
            target_area, self._clipboard_area, self._clipboard_widgets
        )
        self._clipboard_area = None
        self._clipboard_widgets = []
        self._removed_widgets = []
        self._after_change()
        return new_name

    # --------------------------- дисплей в зоне (L4) ---------------------------

    def place_display(self, name: str) -> None:
        """Встроить дисплей слайдов в зону ``name`` (экземпляр один)."""
        self._require_model().set_display_area(name)
        self._after_change()

    def remove_display(self) -> None:
        """Убрать дисплей из раскладки (классический режим)."""
        self._require_model().clear_display_area()
        self._after_change()

    # --------------------------- применение ---------------------------

    def apply(self) -> None:
        """Записать правки раскладки в сырой JSON компонента (UC13)."""
        if self.overlay_model is None or self._component is None:
            return
        from app.lib.config.component.ui.main.schema import (
            MainUIMainWindowOverlayConfigSchema,
        )

        self.overlay_model.normalize_layout()
        raw_untyped = MainUIMainWindowOverlayConfigSchema().dump(
            self.overlay_model.overlay
        )
        raw: Any = _drop_none(dict(raw_untyped))
        main_window = dict(self._component.get("main_window") or {})
        main_window["overlay"] = raw
        self._component["main_window"] = main_window
        self._apply_button.setEnabled(False)
        self.populate()

    # --------------------------- контекстное меню ---------------------------

    def _context_menu(self, pos) -> None:
        """Контекстное меню узла дерева (UC3-UC7, UC10)."""
        # pylint: disable-next=no-name-in-module,import-outside-toplevel
        from PySide6.QtWidgets import QMenu

        item = self._tree.itemAt(pos)
        if item is None or self.overlay_model is None:
            return
        name = item.data(0, _ROLE_AREA)
        if not name:
            return
        menu = QMenu(self)
        self.fill_zone_menu(menu, name)
        menu.exec(self._tree.viewport().mapToGlobal(pos))

    def fill_zone_menu(self, menu, name: str) -> None:
        """Пункты меню зоны (дерево и поле); публично для LayoutField."""
        menu.addAction(
            _("Split horizontally"),
            partial(self._guarded, self.split_area, name, "horizontal"),
        )
        menu.addAction(
            _("Split vertically"),
            partial(self._guarded, self.split_area, name, "vertical"),
        )
        menu.addAction(
            _("Split as table"),
            partial(self._guarded, self.split_area, name, "table"),
        )
        menu.addSeparator()
        menu.addAction(
            _("Insert section before"),
            partial(self._guarded, self.insert_area, name, "before"),
        )
        menu.addAction(
            _("Insert section after"),
            partial(self._guarded, self.insert_area, name, "after"),
        )
        menu.addSeparator()
        menu.addAction(_("Rename…"), lambda: self._rename_dialog(name))
        menu.addAction(
            _("Delete with all children"),
            partial(self._guarded, self.remove_area, name),
        )
        menu.addSeparator()
        menu.addAction(
            _("Properties…"), lambda: self._guarded(self.open_props_dialog, name)
        )
        menu.addAction(_("Cut"), partial(self._guarded, self.cut_subtree, name))
        if self._clipboard_area is not None:
            menu.addAction(_("Paste"), partial(self._guarded, self.paste_subtree, name))
        menu.addSeparator()
        add_menu = menu.addMenu(_("Add widget"))
        placed = set(self.widget_places())
        for widget_type in MainUIWidgetType:
            if widget_type in placed:
                continue
            add_menu.addAction(
                widget_type.value,
                partial(self._guarded, self.add_widget, widget_type, name),
            )
        if self.overlay_model is not None:
            display_zone = self.overlay_model.display_area()
            if display_zone is None:
                menu.addAction(
                    _("Add display"), partial(self._guarded, self.place_display, name)
                )
            elif display_zone == name:
                menu.addAction(
                    _("Remove display"), partial(self._guarded, self.remove_display)
                )

    def _rename_dialog(self, name: str) -> None:
        new_name, ok = QInputDialog.getText(
            self, _("Rename zone"), _("Name:"), text=name
        )
        if ok and new_name and new_name != name:
            self._guarded(self.rename_area, name, new_name)

    def _guarded(self, func, *args) -> None:
        """Выполнить операцию; ошибки модели — в предупреждение."""
        try:
            func(*args)
        except Exception as error:  # pylint: disable=broad-exception-caught
            QMessageBox.warning(self, _("Layout error"), str(error))


__all__ = ["LayoutPanel"]
