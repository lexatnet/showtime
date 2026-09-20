"""Редактор паттернов и flow битстрима: таблица паттернов + список flow.

Паттерн: имя + structure (список неотрицательных чисел; 0 — валидный
тихий бит). flow — упорядоченный список имён паттернов.
"""

import json

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QListWidget,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.lib.i18n import _


class PatternsFlowEditor(QWidget):
    """Таблица паттернов + упорядоченный список flow."""

    def __init__(self, patterns: dict, flow: list, hooks: dict, parent=None) -> None:
        super().__init__(parent)
        self._patterns: dict = json.loads(json.dumps(patterns or {}))
        # В конфиге паттерн — name -> список битов; внутреннее
        # представление редактора — name -> {"structure": [...]}.
        for name, value in self._patterns.items():
            if isinstance(value, list):
                self._patterns[name] = {"structure": value}
        self._hooks: dict = json.loads(json.dumps(hooks or {}))
        self._flow: list = list(flow or [])

        layout = QVBoxLayout(self)

        # ------------------------- паттерны -------------------------
        patterns_box = QGroupBox(_("Patterns"))
        patterns_layout = QVBoxLayout(patterns_box)
        self._table = QTableWidget(0, 2)
        self._table.setHorizontalHeaderLabels([_("Name"), _("Structure (beats)")])
        self._table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        patterns_layout.addWidget(self._table)

        buttons = QHBoxLayout()
        add_btn = QPushButton(_("Add"))
        add_btn.clicked.connect(self._add_pattern)
        remove_btn = QPushButton(_("Delete"))
        remove_btn.clicked.connect(self._remove_pattern)
        buttons.addWidget(add_btn)
        buttons.addWidget(remove_btn)
        buttons.addStretch()
        patterns_layout.addLayout(buttons)
        layout.addWidget(patterns_box)

        for name in self._patterns:
            self._append_pattern_row(name)

        # --------------------------- flow ---------------------------
        flow_box = QGroupBox(_("Flow (pattern order)"))
        flow_layout = QVBoxLayout(flow_box)
        self._flow_list = QListWidget()
        self._flow_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        flow_layout.addWidget(self._flow_list)
        flow_buttons = QHBoxLayout()
        flow_add = QPushButton(_("Add…"))
        flow_add.clicked.connect(self._flow_add)
        flow_remove = QPushButton(_("Remove"))
        flow_remove.clicked.connect(self._flow_remove)
        flow_up = QPushButton("↑")
        flow_up.clicked.connect(lambda: self._flow_move(-1))
        flow_down = QPushButton("↓")
        flow_down.clicked.connect(lambda: self._flow_move(1))
        for btn in (flow_add, flow_remove, flow_up, flow_down):
            flow_buttons.addWidget(btn)
        flow_buttons.addStretch()
        flow_layout.addLayout(flow_buttons)
        layout.addWidget(flow_box)
        self._reload_flow()

    # --------------------------- паттерны ------------------------------

    def _append_pattern_row(self, name: str) -> None:
        row = self._table.rowCount()
        self._table.insertRow(row)
        name_item = QTableWidgetItem(name)
        name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self._table.setItem(row, 0, name_item)
        structure = self._patterns.get(name, {}).get("structure", [])
        self._table.setItem(
            row, 1, QTableWidgetItem(" ".join(str(v) for v in structure))
        )

    def _add_pattern(self) -> None:
        name, ok = QInputDialog.getText(self, _("New pattern"), _("Pattern name:"))
        name = (name or "").strip()
        if not ok or not name or name in self._patterns:
            return
        self._patterns[name] = {"structure": [1]}
        self._append_pattern_row(name)

    def _remove_pattern(self) -> None:
        row = self._table.currentRow()
        if row < 0:
            return
        name_item = self._table.item(row, 0)
        name = name_item.text() if name_item is not None else ""
        self._table.removeRow(row)
        self._patterns.pop(name, None)
        self._flow = [item for item in self._flow if item != name]

    # ----------------------------- flow --------------------------------

    def _reload_flow(self) -> None:
        self._flow_list.clear()
        self._flow_list.addItems(self._flow)

    def _flow_add(self) -> None:
        if not self._patterns:
            return
        combo = QComboBox()
        combo.addItems(list(self._patterns.keys()))
        dialog = QInputDialog(self)
        dialog.setWindowTitle(_("Add to flow"))
        combo.setParent(dialog)
        layout = QVBoxLayout(dialog)
        layout.addWidget(combo)
        ok_button = QPushButton("OK")
        ok_button.clicked.connect(dialog.accept)
        layout.addWidget(ok_button)
        if dialog.exec() and combo.currentText():
            self._flow.append(combo.currentText())
            self._reload_flow()

    def _flow_remove(self) -> None:
        row = self._flow_list.currentRow()
        if row >= 0:
            self._flow.pop(row)
            self._reload_flow()

    def _flow_move(self, direction: int) -> None:
        row = self._flow_list.currentRow()
        new_row = row + direction
        if row < 0 or new_row < 0 or new_row >= len(self._flow):
            return
        self._flow[row], self._flow[new_row] = (
            self._flow[new_row],
            self._flow[row],
        )
        self._reload_flow()
        self._flow_list.setCurrentRow(new_row)

    # --------------------------- сборка --------------------------------

    def collect(self) -> dict:
        """Собрать patterns/flow/hooks из формы.

        Возвращает {"patterns":…, "flow":…, "hooks":…}.
        Ошибки структуры (не число, отрицательное) дают строку ошибки
        в error, иначе error is None.
        """
        error = None
        patterns: dict = {}
        for row in range(self._table.rowCount()):
            name_item = self._table.item(row, 0)
            raw_item = self._table.item(row, 1)
            if name_item is None or raw_item is None:
                continue
            name = name_item.text()
            raw = raw_item.text().strip()
            values: list[int] = []
            for token in raw.split():
                try:
                    value = int(token)
                except ValueError:
                    error = _("Pattern «{}»: «{}» is not a number").format(name, token)
                    values = []
                    break
                if value < 0:
                    error = _("Pattern «{}»: negative values are not allowed").format(
                        name
                    )
                    values = []
                    break
                values.append(value)
            if values:
                patterns[name] = values
        flow = list(self._flow)
        unknown = [name for name in flow if name not in patterns]
        if unknown and error is None:
            error = _("Flow references unknown patterns: {}").format(", ".join(unknown))
        return {
            "patterns": patterns if error is None else self._patterns,
            "flow": flow if error is None else self._flow,
            "hooks": self._hooks,
            "error": error,
        }


__all__ = [
    "PatternsFlowEditor",
]
