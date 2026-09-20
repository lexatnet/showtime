"""Док-панель «Dock-панели» в config_editor (этап L6, юзкейсы UC19-UC21, UC23).

Список dock-панелей выбранного main-ui компонента поверх Qt-free
DocksEditorModel: создание/удаление панелей (UC19, UC23), свойства,
вкладки и tab_with (UC20-UC21). «Применить» сериализует docks обратно
в сырой JSON компонента модели редактора (roundtrip через схему).
Геометрия (dock_state) — источник истины из QMainWindow (UC22, вне
этой панели; roundtrip проверен в test_dock_state.py).
"""

import logging
from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (  # pylint: disable=no-name-in-module
    QComboBox,
    QDockWidget,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.lib.component.ui.config_editor.model import EditorModel
from app.lib.component.ui.main.dock_editor import (
    DocksEditorModel,
    ExceptionDockEditor,
)
from app.lib.dto.component.ui.main.config import MainUIDocksConfig, MainUIWidgetType
from app.lib.i18n import _

logger = logging.getLogger(__name__)

_UI_MAIN_TYPE = "ui_main"
_PANELS_ROLE = 0x0100  # Qt.ItemDataRole.UserRole — id панели в элементе списка
_TAB_ROLE = 0x0101  # индекс вкладки-группы в элементе дерева
_WIDGET_ROLE = 0x0102  # тип виджета в дочернем элементе дерева


class DockPanelEditor(QDockWidget):
    """Панель редактирования dock-панелей main-ui компонента."""

    def __init__(self, model: EditorModel, parent=None) -> None:
        super().__init__(_("Dock panels"), parent)
        self.model = model
        self.setObjectName("dock_panel_editor")
        self.docks_model: Optional[DocksEditorModel] = None
        self._component: Optional[Dict[str, Any]] = None
        self._had_docks_section = False
        self._filling = False  # сигнал полей при заполнении формы игнорируются
        # offscreen-тесты: модальные диалоги виснут — False заглушает warnings
        self.confirm_errors = True
        self.last_error: Optional[str] = None

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(4, 4, 4, 4)

        self._panels_list = QListWidget()
        # pylint: disable-next=no-member
        self._panels_list.currentRowChanged.connect(self._on_select_panel)
        root.addWidget(self._panels_list)

        form = QFormLayout()
        self._id_edit = QLineEdit()
        self._id_edit.setReadOnly(True)
        form.addRow("id", self._id_edit)
        self._title_edit = QLineEdit()
        self._title_edit.editingFinished.connect(
            self._on_title_changed  # pylint: disable=no-member
        )
        form.addRow(_("Title"), self._title_edit)
        self._area_combo = QComboBox()
        self._area_combo.addItems(["LEFT", "RIGHT", "TOP", "BOTTOM"])
        self._area_combo.currentTextChanged.connect(
            self._on_area_changed  # pylint: disable=no-member
        )
        form.addRow(_("Area"), self._area_combo)
        self._size_spin = QSpinBox()
        self._size_spin.setRange(0, 9999)
        self._size_spin.setSpecialValueText(_("default"))
        self._size_spin.valueChanged.connect(
            self._on_size_changed  # pylint: disable=no-member
        )
        form.addRow(_("Area size"), self._size_spin)
        self._floating_combo = QComboBox()
        self._floating_combo.addItems([_("default"), _("yes"), _("no")])
        self._floating_combo.currentIndexChanged.connect(
            self._on_floating_changed  # pylint: disable=no-member
        )
        form.addRow(_("Floating"), self._floating_combo)
        self._tab_with_combo = QComboBox()
        self._tab_with_combo.currentIndexChanged.connect(
            self._on_tab_with_changed  # pylint: disable=no-member
        )
        form.addRow(_("Start as tab of panel"), self._tab_with_combo)
        self._tabs_tree = QTreeWidget()
        self._tabs_tree.setHeaderHidden(True)
        form.addRow(_("Tabs"), self._tabs_tree)
        root.addLayout(form)

        tabs_buttons = QHBoxLayout()
        self._tab_combo = QComboBox()
        for widget_type in MainUIWidgetType:
            self._tab_combo.addItem(widget_type.value, widget_type)
        tabs_buttons.addWidget(self._tab_combo)
        add_tab_button = QPushButton(_("Add tab"))
        add_tab_button.clicked.connect(self.add_tab)  # pylint: disable=no-member
        add_to_tab_button = QPushButton(_("Add to tab"))
        add_to_tab_button.clicked.connect(self.add_to_tab)  # pylint: disable=no-member
        remove_tab_button = QPushButton(_("Remove"))
        remove_tab_button.clicked.connect(self.remove_tab)  # pylint: disable=no-member
        tabs_buttons.addWidget(add_tab_button)
        tabs_buttons.addWidget(add_to_tab_button)
        tabs_buttons.addWidget(remove_tab_button)
        root.addLayout(tabs_buttons)

        buttons = QHBoxLayout()
        create_button = QPushButton(_("Create panel…"))
        create_button.clicked.connect(self.create_panel)  # pylint: disable=no-member
        delete_button = QPushButton(_("Delete panel"))
        delete_button.clicked.connect(self.delete_panel)  # pylint: disable=no-member
        self._apply_button = QPushButton(_("Apply"))
        self._apply_button.setEnabled(False)
        self._apply_button.clicked.connect(self.apply)  # pylint: disable=no-member
        buttons.addWidget(create_button)
        buttons.addWidget(delete_button)
        buttons.addWidget(self._apply_button)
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
        """Перечитать docks из модели компонента и перестроить список."""
        self._component = self._find_ui_main()
        self.docks_model = None
        self._had_docks_section = False
        self._panels_list.clear()
        if self._component is None:
            self._apply_button.setEnabled(False)
            return
        raw = (self._component.get("main_window") or {}).get("docks")
        if raw:
            from app.lib.config.component.ui.main.schema import (
                MainUIDocksConfigSchema,
            )

            docks = MainUIDocksConfigSchema().load(raw)
            self._had_docks_section = True
        else:
            docks = MainUIDocksConfig()
        self.docks_model = DocksEditorModel(docks, overlay=self._overlay_model())
        self._apply_button.setEnabled(False)
        self._fill_panels_list()

    def _overlay_model(self) -> Any:
        """Overlay-модель панели «Раскладка» (если открыта) для уникальности."""
        layout_panel = getattr(self.window(), "_layout_panel", None)
        return getattr(layout_panel, "overlay_model", None)

    # --------------------------- список/форма ---------------------------

    def panel_ids(self) -> List[str]:
        """Идентификаторы панелей в порядке модели (для тестов и меню)."""
        if self.docks_model is None:
            return []
        return [panel.id for panel in self.docks_model.docks.panels]

    def _fill_panels_list(self) -> None:
        current = self._selected_id()
        self._panels_list.blockSignals(True)
        self._panels_list.clear()
        for panel_id in self.panel_ids():
            row = self._panels_list.count()
            self._panels_list.addItem(panel_id)
            self._panels_list.item(row).setData(_PANELS_ROLE, panel_id)
            if panel_id == current:
                self._panels_list.setCurrentRow(row)
        self._panels_list.blockSignals(False)
        self._fill_form()
        self._fill_tab_with_combo()

    def _selected_id(self) -> Optional[str]:
        item = self._panels_list.currentItem()
        return item.data(_PANELS_ROLE) if item is not None else None

    def _selected_panel(self) -> Any:
        if self.docks_model is None:
            return None
        panel_id = self._selected_id()
        if panel_id is None:
            return None
        for panel in self.docks_model.docks.panels:
            if panel.id == panel_id:
                return panel
        return None

    def _fill_tab_with_combo(self) -> None:
        panel = self._selected_panel()
        self._tab_with_combo.blockSignals(True)
        self._tab_with_combo.clear()
        self._tab_with_combo.addItem(_("(none)"), None)
        for panel_id in self.panel_ids():
            if panel is not None and panel_id == panel.id:
                continue
            self._tab_with_combo.addItem(panel_id, panel_id)
        if panel is not None and panel.tab_with is not None:
            index = self._tab_with_combo.findData(panel.tab_with)
            if index >= 0:
                self._tab_with_combo.setCurrentIndex(index)
        self._tab_with_combo.blockSignals(False)

    def _on_select_panel(self, _row: int) -> None:
        self._fill_form()
        self._fill_tab_with_combo()

    def _fill_form(self) -> None:
        """Заполнить поля формы из выбранной панели."""
        panel = self._selected_panel()
        enabled = panel is not None
        for widget in (
            self._id_edit,
            self._title_edit,
            self._area_combo,
            self._size_spin,
            self._floating_combo,
        ):
            widget.setEnabled(enabled)
        self._tabs_tree.clear()
        if panel is None:
            self._id_edit.clear()
            self._title_edit.clear()
            return
        self._filling = True
        try:
            self._id_edit.setText(panel.id)
            self._title_edit.setText(panel.title or "")
            self._area_combo.setCurrentText(panel.area.value)
            self._size_spin.setValue(panel.size if panel.size is not None else 0)
            self._floating_combo.setCurrentIndex(
                {None: 0, True: 1, False: 2}[panel.floating]
            )
            for gi, group in enumerate(panel.tabs):
                top = QTreeWidgetItem(
                    [group.title or " + ".join(t.value for t in group.widgets)]
                )
                top.setData(0, _TAB_ROLE, gi)
                for tab_type in group.widgets:
                    child = QTreeWidgetItem([tab_type.value])
                    child.setData(0, _WIDGET_ROLE, tab_type.value)
                    top.addChild(child)
                self._tabs_tree.addTopLevelItem(top)
        finally:
            self._filling = False

    def _current_tab(self) -> Optional[MainUIWidgetType]:
        """Выбранный тип вкладки (StrEnum хранится в QComboBox строкой)."""
        try:
            return MainUIWidgetType(self._tab_combo.currentText())
        except ValueError:
            return None

    def _selected_tab_index(self) -> Optional[int]:
        """Индекс вкладки, выбранной в дереве (верхний уровень)."""
        item = self._tabs_tree.currentItem()
        while item is not None and item.parent() is not None:
            item = item.parent()
        return item.data(0, _TAB_ROLE) if item is not None else None

    def _selected_widget_type(self) -> Optional[MainUIWidgetType]:
        """Тип виджета, выбранный в дереве (дочерний элемент вкладки)."""
        item = self._tabs_tree.currentItem()
        if item is None or item.parent() is None:
            return None
        try:
            return MainUIWidgetType(item.data(0, _WIDGET_ROLE))
        except ValueError:
            return None

    # --------------------------- операции ---------------------------

    def _guard(self, func, *args, **kwargs) -> None:
        try:
            func(*args, **kwargs)
        except ExceptionDockEditor as error:
            self.last_error = str(error)
            if self.confirm_errors:
                QMessageBox.warning(self, _("Dock panels error"), str(error))

    def _changed(self) -> None:
        if not self._filling:
            self._apply_button.setEnabled(True)

    def create_panel(self) -> None:
        """Создать панель с уникальным id (UC19)."""
        if self.docks_model is None:
            return
        panel_id, ok = QInputDialog.getText(self, _("Create panel"), _("id:"))
        if not ok or not panel_id:
            return
        self._guard(self.docks_model.create_panel, panel_id)
        self._changed()
        self._fill_panels_list()
        self._select(panel_id)

    def delete_panel(self) -> None:
        """Удалить выбранную панель; её виджеты освобождаются (UC23)."""
        panel_id = self._selected_id()
        if panel_id is None or self.docks_model is None:
            return
        self._guard(self.docks_model.delete_panel, panel_id)
        self._changed()
        self._fill_panels_list()

    def add_tab(self) -> None:
        """Добавить вкладку с выбранным виджетом (UC20)."""
        panel_id = self._selected_id()
        widget_type = self._current_tab()
        if panel_id is None or widget_type is None or self.docks_model is None:
            return
        self._guard(self.docks_model.add_tab, panel_id, widget_type)
        self._changed()
        self._fill_form()

    def add_to_tab(self) -> None:
        """Добавить виджет в выбранную вкладку-группу (splitter)."""
        panel_id = self._selected_id()
        widget_type = self._current_tab()
        tab_index = self._selected_tab_index()
        if (
            panel_id is None
            or widget_type is None
            or tab_index is None
            or self.docks_model is None
        ):
            return
        self._guard(self.docks_model.add_to_tab, panel_id, tab_index, widget_type)
        self._changed()
        self._fill_form()

    def remove_tab(self) -> None:
        """Убрать виджет из вкладки; последнюю пару «вкладка×виджет» нельзя."""
        panel_id = self._selected_id()
        widget_type = self._selected_widget_type()
        panel = self._selected_panel()
        if panel_id is None or widget_type is None or self.docks_model is None:
            self.last_error = _("Select a widget under a tab to remove")
            if self.confirm_errors:
                QMessageBox.warning(self, _("Dock panels error"), self.last_error)
            return
        if panel is not None and self._is_last_widget(panel, widget_type):
            self.last_error = _("Cannot remove the last tab of a panel")
            if self.confirm_errors:
                QMessageBox.warning(
                    self,
                    _("Dock panels error"),
                    self.last_error,
                )
            return
        self._guard(self.docks_model.remove_tab, panel_id, widget_type)
        self._changed()
        self._fill_form()

    @staticmethod
    def _is_last_widget(panel: Any, widget_type: MainUIWidgetType) -> bool:
        """Тип — единственный виджет всех вкладок панели?"""
        placed = [t for group in panel.tabs for t in group.widgets]
        return placed == [widget_type]

    def _select(self, panel_id: str) -> None:
        for row in range(self._panels_list.count()):
            if self._panels_list.item(row).data(_PANELS_ROLE) == panel_id:
                self._panels_list.setCurrentRow(row)
                return

    # --------------------- правки свойств формы ---------------------

    def _on_title_changed(self) -> None:
        panel_id = self._selected_id()
        if panel_id is None or self.docks_model is None:
            return
        self._guard(
            self.docks_model.update_panel, panel_id, title=self._title_edit.text()
        )
        self._changed()

    def _on_area_changed(self, area_name: str) -> None:
        panel_id = self._selected_id()
        if panel_id is None or self.docks_model is None or not area_name:
            return
        from app.lib.dto.component.ui.main.config import MainUIDockArea

        self._guard(
            self.docks_model.update_panel, panel_id, area=MainUIDockArea(area_name)
        )
        self._changed()

    def _on_size_changed(self, value: int) -> None:
        panel_id = self._selected_id()
        if panel_id is None or self.docks_model is None:
            return
        self._guard(self.docks_model.update_panel, panel_id, size=value or None)
        self._changed()

    def _on_floating_changed(self, index: int) -> None:
        panel_id = self._selected_id()
        if panel_id is None or self.docks_model is None:
            return
        self._guard(
            self.docks_model.update_panel,
            panel_id,
            floating={1: True, 2: False}.get(index),
        )
        self._changed()

    def _on_tab_with_changed(self, index: int) -> None:
        panel_id = self._selected_id()
        if panel_id is None or self.docks_model is None or index < 0:
            return
        self._guard(
            self.docks_model.update_panel,
            panel_id,
            tab_with=self._tab_with_combo.itemData(index),
        )
        self._changed()

    # --------------------------- применение ---------------------------

    def apply(self) -> None:
        """Записать docks в сырой JSON компонента (UC19-UC23)."""
        if self.docks_model is None or self._component is None:
            return
        if not self.docks_model.docks.panels and not self._had_docks_section:
            return
        empty = [
            panel.id
            for panel in self.docks_model.docks.panels
            if not any(group.widgets for group in panel.tabs)
        ]
        if empty:
            self.last_error = _("Panels without tabs: {}").format(", ".join(empty))
            if self.confirm_errors:
                QMessageBox.warning(self, _("Dock panels error"), self.last_error)
            return
        from app.lib.config.component.ui.main.schema import (
            MainUIDocksConfigSchema,
        )

        raw_untyped = MainUIDocksConfigSchema().dump(self.docks_model.docks)
        raw: Any = _drop_none(dict(raw_untyped))
        main_window = dict(self._component.get("main_window") or {})
        main_window["docks"] = raw
        self._component["main_window"] = main_window
        self._had_docks_section = True
        self._apply_button.setEnabled(False)


def _drop_none(value: Any) -> Any:
    """Рекурсивно убрать None (повторяет ComponentConfigSchema._drop_none)."""
    if isinstance(value, dict):
        return {k: _drop_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_drop_none(v) for v in value]
    return value
