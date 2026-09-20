"""Редактор горячих клавиш ui_main: таблица trigger → action.

action выбирается из комбобокса (ALLOWED_ACTIONS + «скрипт…» для
пользовательского пути), trigger — свободный текст (QKeySequence-строка
или StandardKey.*).
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.lib.component.ui.main.shortcut_engine import ShortcutEngine
from app.lib.i18n import _

# конец списка действий — после него можно задать свой скрипт
_CUSTOM_ACTION = _("(custom script)")


class ShortcutsEditor(QWidget):
    """Таблица trigger → action шорткатов главного окна."""

    def __init__(self, shortcuts: list | None = None, parent=None) -> None:
        super().__init__(parent)
        self._rows: list[list[str]] = [
            [str(item.get("trigger", "")), str(item.get("action", ""))]
            for item in (shortcuts or [])
        ]

        box = QGroupBox(_("Hotkeys"))
        layout = QVBoxLayout(box)
        self._table = QTableWidget(0, 2)
        self._table.setHorizontalHeaderLabels([_("Key"), _("Action")])
        self._table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        layout.addWidget(self._table)

        buttons = QHBoxLayout()
        add_button = QPushButton(_("Add"))
        add_button.clicked.connect(self._add_row)
        remove_button = QPushButton(_("Delete"))
        remove_button.clicked.connect(self._remove_row)
        script_button = QPushButton(_("Script from disk…"))
        script_button.setToolTip(
            _("Choose a .py script path for «(custom script)» on the selected row")
        )
        script_button.clicked.connect(self._pick_script)
        buttons.addWidget(add_button)
        buttons.addWidget(remove_button)
        buttons.addWidget(script_button)
        buttons.addStretch()
        layout.addLayout(buttons)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)

        for trigger, action in self._rows:
            self._append_row(trigger, action)

    # --------------------------- строки ---------------------------------

    def _append_row(self, trigger: str, action: str) -> None:
        row = self._table.rowCount()
        self._table.insertRow(row)
        self._table.setItem(row, 0, QTableWidgetItem(trigger))
        combo = QComboBox()
        combo.addItem(action, action)
        for allowed in sorted(ShortcutEngine.ALLOWED_ACTIONS):
            if allowed != action:
                combo.addItem(allowed, allowed)
        combo.addItem(_CUSTOM_ACTION, _CUSTOM_ACTION)
        combo.setCurrentIndex(0)
        combo.currentIndexChanged.connect(lambda _index, r=row: self._action_changed(r))
        combo.currentTextChanged.connect(lambda _text, r=row: self._sync_action_cell(r))
        self._table.setCellWidget(row, 1, combo)
        self._table.setItem(row, 1, QTableWidgetItem(action))

    def _action_changed(self, row: int) -> None:
        combo = self._table.cellWidget(row, 1)
        if not isinstance(combo, QComboBox):
            return
        if combo.currentData() == _CUSTOM_ACTION:
            # пользовательский скрипт: свободный текст в ячейке
            self._sync_action_cell(row)

    def _sync_action_cell(self, row: int) -> None:
        combo = self._table.cellWidget(row, 1)
        item = self._table.item(row, 1)
        if not isinstance(combo, QComboBox) or item is None:
            return
        if combo.currentData() == _CUSTOM_ACTION:
            # текст редактируется в ячейке напрямую
            return
        item.setText(combo.currentData() or "")

    def _add_row(self) -> None:
        self._append_row("", "toggle_pause")

    def _remove_row(self) -> None:
        row = self._table.currentRow()
        if row >= 0:
            self._table.removeRow(row)

    def _pick_script(self) -> None:
        """Выбрать .py-скрипт с диска: путь становится действием строки.

        Комбо переключается на «(свой скрипт)», путь пишется в action-ячейку
        (она редактируется свободным текстом, как и раньше).
        """
        row = self._table.currentRow()
        if row < 0:
            return
        # pylint: disable-next=no-name-in-module
        from PySide6.QtWidgets import QFileDialog

        path, _unused = QFileDialog.getOpenFileName(
            self, _("Action script"), "", "Python (*.py);;All files (*)"
        )
        if not path:
            return
        combo = self._table.cellWidget(row, 1)
        if isinstance(combo, QComboBox):
            index = combo.findData(_CUSTOM_ACTION)
            if index >= 0:
                combo.setCurrentIndex(index)
        item = self._table.item(row, 1)
        if item is not None:
            item.setText(path)

    # --------------------------- сборка ---------------------------------

    def collect(self) -> list[dict[str, str]]:
        """Собрать shortcuts: [{trigger, action}], пустые строки пропущены."""
        result: list[dict[str, str]] = []
        for row in range(self._table.rowCount()):
            trigger_item = self._table.item(row, 0)
            action_item = self._table.item(row, 1)
            trigger = (trigger_item.text() if trigger_item is not None else "").strip()
            action = (action_item.text() if action_item is not None else "").strip()
            if trigger and action:
                result.append({"trigger": trigger, "action": action})
        return result


__all__ = [
    "ShortcutsEditor",
]
