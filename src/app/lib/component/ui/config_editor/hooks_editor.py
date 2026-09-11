"""Редактор hook-событий компонента: таблица событие → путь к скрипту.

Имена событий передаются извне (по типу компонента), значения — строки
(путь/URI/выражение hook-скрипта). События с пустым значением НЕ пишутся
в результат (hooks хранит только назначенные).
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class HooksEditor(QWidget):
    """Таблица hook-событий компонента (событие — путь к скрипту)."""

    def __init__(
        self, hook_names: list[str], hooks: dict | None = None, parent=None
    ) -> None:
        super().__init__(parent)
        self._hook_names: list[str] = list(hook_names)
        self._values: dict[str, str] = {
            name: str((hooks or {}).get(name, "")) for name in self._hook_names
        }

        box = QGroupBox("Hooks (скрипты на события)")
        layout = QVBoxLayout(box)
        self._table = QTableWidget(len(self._hook_names), 2)
        self._table.setHorizontalHeaderLabels(["Событие", "Скрипт / путь"])
        self._table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        for row, name in enumerate(self._hook_names):
            name_item = QTableWidgetItem(name)
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self._table.setItem(row, 0, name_item)
            self._table.setItem(row, 1, QTableWidgetItem(self._values[name]))
        table_layout = QHBoxLayout()
        table_layout.addWidget(self._table)
        clear_button = QPushButton("Очистить")
        clear_button.clicked.connect(self._clear_current)
        table_layout.addWidget(clear_button)
        layout.addLayout(table_layout)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)

    def _clear_current(self) -> None:
        row = self._table.currentRow()
        item = self._table.item(row, 1) if row >= 0 else None
        if item is not None:
            item.setText("")

    def collect(self) -> dict:
        """Собрать hooks: только события с непустым значением."""
        result: dict[str, str] = {}
        for row, name in enumerate(self._hook_names):
            item = self._table.item(row, 1)
            value = (item.text() if item is not None else "").strip()
            if value:
                result[name] = value
        return result


__all__ = [
    "HooksEditor",
]
