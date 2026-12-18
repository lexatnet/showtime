"""Окно редактора схемы: сцена графа + панель инструментов + сохранение."""

import json
import logging
from typing import TYPE_CHECKING, Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QAction

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QToolBar,
)

from app.lib.component.ui.common.geometry_memo import GeometryMemo
from app.lib.component.ui.config_editor.model import EditorModel
from app.lib.config.config import format_validation_error
from app.lib.config.data import ConfigDataSchema
from app.lib.i18n import _

from .dock_panel import DockPanelEditor
from .scene import EditorScene
from .zoomable_view import ZoomableView

if TYPE_CHECKING:
    from .layout_panel import LayoutPanel

logger = logging.getLogger(__name__)


class ConfigEditorWindow(QMainWindow):
    """Окно визуального редактора конфигурации."""

    def __init__(self, model: EditorModel, parent=None) -> None:
        super().__init__(parent)
        self.model = model
        self.setWindowTitle(_("Schema editor"))
        self.resize(1000, 640)
        self.default_save_path: str | None = None
        # колбэк «Применить» живого приложения (MainWindow.apply_config);
        # None — окно открыто standalone (-e/--edit), кнопка скрыта
        self.apply_to_window = None
        # offscreen-тесты: модальные диалоги виснут — False заглушает вопрос
        self.confirm_new = True
        self._component_dialog_geometry = GeometryMemo()
        self._layout_panel: Optional["LayoutPanel"] = None
        self._dock_panel: DockPanelEditor | None = None
        self._update_title()

        self.scene = EditorScene(model, self)
        self.scene.link_created = self.create_link_dialog
        self.scene.edge_action = self.on_edge_action
        self.view = ZoomableView(self.scene)
        self.setCentralWidget(self.view)
        self.view.viewport_changed.connect(self.view.minimap.refresh)
        self.scene.changed.connect(lambda *_: self.view.minimap.refresh())
        # как в главном окне: разрешить вклеивание панелей друг в друга
        # (по умолчанию QMainWindow nesting выключен)
        self.setDockNestingEnabled(True)

        self._toolbar = QToolBar()
        # objectName обязателен: saveState() включает только именованные тулбары
        self._toolbar.setObjectName("editor_toolbar")
        self.addToolBar(self._toolbar)

        open_action = QAction(_("Open…"), self)
        open_action.triggered.connect(self.open_config)
        self._toolbar.addAction(open_action)

        layout_action = QAction(_("Arrange"), self)
        layout_action.triggered.connect(self.auto_layout)
        self._toolbar.addAction(layout_action)

        fit_action = QAction(_("Fit"), self)
        fit_action.triggered.connect(self.fit_scene)
        self._toolbar.addAction(fit_action)

        add_action = QAction(_("Add component"), self)
        add_action.triggered.connect(self.add_component_dialog)
        self._toolbar.addAction(add_action)

        save_action = QAction(_("Save…"), self)
        save_action.triggered.connect(self.save_as)
        self._toolbar.addAction(save_action)

        new_action = QAction(_("New"), self)
        new_action.triggered.connect(self.new_config)
        self._toolbar.addAction(new_action)

        panels_menu = self.menuBar().addMenu(_("Panels"))
        panels_menu.addAction(_("Layout"), self.toggle_layout_panel)
        panels_menu.addAction(_("Dock panels"), self.toggle_dock_panel)

    def toggle_layout_panel(self) -> None:
        """Показать/скрыть док-панель «Раскладка» (ленивое создание)."""
        from .layout_panel import LayoutPanel

        if self._layout_panel is None:
            self._layout_panel = LayoutPanel(self.model, self)
            self.addDockWidget(
                Qt.DockWidgetArea.RightDockWidgetArea, self._layout_panel
            )
            self._layout_panel.show()
            return
        self._layout_panel.setVisible(not self._layout_panel.isVisible())

    def toggle_dock_panel(self) -> None:
        """Показать/скрыть док-панель «Dock-панели» (ленивое создание)."""
        if self._dock_panel is None:
            self._dock_panel = DockPanelEditor(self.model, self)
            self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self._dock_panel)
            self._dock_panel.show()
            return
        self._dock_panel.setVisible(not self._dock_panel.isVisible())

    def ensure_apply_action(self) -> None:
        """Добавить «Применить к приложению» (живой запуск, этап A8).

        Вызывается MainWindow.open_config_editor ПОСЛЕ установки
        apply_to_window; в standalone-редакторе (-e/--edit) не вызывается.
        """
        if self.apply_to_window is None:
            return
        if any(a.text() == _("Apply to application") for a in self._toolbar.actions()):
            return
        apply_action = QAction(_("Apply to application"), self)
        apply_action.triggered.connect(self.apply_to_running_app)
        self._toolbar.addAction(apply_action)

    def apply_to_running_app(self) -> None:
        """Применить текущую модель к живому главному окну (этап A8)."""
        if self.apply_to_window is None:
            return
        data = self.model.to_config_data()
        self.apply_to_window(data)

    # ------------------------------ связи -------------------------------

    def create_link_dialog(self, source: str, target: str) -> None:
        """Диалог протоколов для новой связи source -> target."""
        from .link_dialog import LinkProtocolsDialog

        dialog = LinkProtocolsDialog(
            source,
            target,
            selected=[],
            parent=self,
            allowed=self.model.allowed_protocols(source, target),
        )
        if dialog.exec() and dialog.protocols:
            self.model.add_link(source, target, dialog.protocols)
            self.scene.rebuild()

    def on_edge_action(self, edge, action: str) -> None:
        """Меню ребра: изменить протоколы / удалить связь."""
        from .link_dialog import LinkProtocolsDialog

        source, target = edge.source.name, edge.target.name
        if action == "remove":
            self.model.remove_link(source, target)
            self.scene.rebuild()
            return
        if action == "edit":
            connection = self.model.connection_for_link(source, target)
            selected = connection.protocols if connection else []
            dialog = LinkProtocolsDialog(
                source,
                target,
                selected=selected,
                parent=self,
                allowed=self.model.allowed_protocols(source, target),
            )
            if dialog.exec() and dialog.protocols is not None:
                if dialog.protocols:
                    self.model.set_link_protocols(source, target, dialog.protocols)
                else:
                    self.model.remove_link(source, target)
                self.scene.rebuild()

    # --------------------------- операции ------------------------------

    def auto_layout(self) -> None:
        """Упорядочить блоки автоматически и перерисовать сцену."""
        self.model.auto_layout()
        self.scene.rebuild()
        self.fit_scene()

    def fit_scene(self) -> None:
        """Вписать всю схему в окно (кнопка «Вписать» и после раскладок)."""
        self.view.fit()

    def open_config(self) -> None:
        """Загрузить конфигурацию из выбранного JSON-файла."""
        from marshmallow import ValidationError

        path, _unused = QFileDialog.getOpenFileName(
            self, _("Open configuration"), "", "JSON (*.json)"
        )
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            ConfigDataSchema().load(data)
            self.model = EditorModel.from_config_data(data)
        except (OSError, json.JSONDecodeError, ValidationError) as error:
            QMessageBox.warning(self, _("Loading error"), str(error))
            return
        self.default_save_path = path
        self._reload_scene()
        if self._layout_panel is not None:
            self._layout_panel.model = self.model
            self._layout_panel.reload()

    def new_config(self) -> None:
        """Сбросить редактор к пустой схеме (файл создаётся при сохранении)."""
        if self.confirm_new and self.model.components:
            answer = QMessageBox.question(
                self,
                _("New configuration"),
                _(
                    "Create a new configuration? Unsaved changes to the current "
                    "schema will be lost."
                ),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.model = EditorModel.from_config_data({"components": [], "connections": []})
        self.default_save_path = None
        self._reload_scene()
        self._update_title()
        if self._layout_panel is not None:
            self._layout_panel.model = self.model
            self._layout_panel.reload()
        if self._dock_panel is not None:
            self._dock_panel.model = self.model
            self._dock_panel.reload()

    def _reload_scene(self) -> None:
        """Перестроить сцену под текущую модель и вписать в окно."""
        self.scene = EditorScene(self.model, self)
        self.scene.link_created = self.create_link_dialog
        self.scene.edge_action = self.on_edge_action
        self.view.setScene(self.scene)
        self.fit_scene()

    def _update_title(self) -> None:
        """Заголовок окна: имя редактируемого конфига."""
        if self.default_save_path:
            self.setWindowTitle(_("Schema editor — {}").format(self.default_save_path))
        else:
            self.setWindowTitle(_("Schema editor"))

    def add_component_dialog(self) -> None:
        from .dialogs import AddComponentDialog

        dialog = AddComponentDialog(self)
        if dialog.exec() and dialog.component is not None:
            self.model.add_component(dialog.component)
            self.scene.rebuild()

    def edit_component(self, name: str) -> None:
        from app.lib.component.ui.common.geometry_memo import (
            run_dialog_with_geometry,
        )

        from .component_form import ComponentEditDialog

        component = self.model.find_component(name)
        dialog = ComponentEditDialog(component, self)
        if run_dialog_with_geometry(dialog, self._component_dialog_geometry):
            new_name = dialog.new_name
            if new_name != name:
                self.model.rename_component(name, new_name)
            updated = dialog.result_component
            self.model.update_component(new_name, updated)
            self.scene.rebuild()

    def remove_component(self, name: str) -> None:
        answer = QMessageBox.question(
            self,
            _("Delete component"),
            _("Delete component «{}» and all its links?").format(name),
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.model.remove_component(name)
            self.scene.rebuild()

    # --------------------------- сохранение ----------------------------

    def save_as(self) -> None:
        if self.default_save_path:
            self.save_to(self.default_save_path)
            return
        path, _unused = QFileDialog.getSaveFileName(
            self, _("Save configuration"), "", "JSON (*.json)"
        )
        if not path:
            return
        self.save_to(path)

    def save_to(self, path: str) -> list[str]:
        """Сохранить конфиг; вернуть список ошибок валидации (пуст — ок)."""
        errors = self.validate()
        if errors:
            QMessageBox.warning(self, _("Validation errors"), "\n".join(errors))
            return errors
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.model.to_config_data(), f, indent=2, ensure_ascii=False)
        return []

    def validate(self) -> list[str]:
        schema = ConfigDataSchema()
        try:
            schema.load(self.model.to_config_data())
        except Exception as error:  # pylint: disable=broad-exception-caught
            return format_validation_error(
                getattr(error, "messages", None) or str(error)
            )
        return []


__all__ = [
    "ConfigEditorWindow",
]
