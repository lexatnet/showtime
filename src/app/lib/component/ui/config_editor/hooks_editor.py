"""Редактор hook-событий компонента: таблица событие → путь к скрипту.

Имена событий передаются извне (по типу компонента), значения — строки
(путь/URI/выражение hook-скрипта). События с пустым значением НЕ пишутся
в результат (hooks хранит только назначенные).

Этап 4 плана «Редактор hook-скриптов»: двойной клик или кнопка «…» на
строке открывает ScriptEditDialog (inline-скрипт с подсветкой/автодополнением/
live-валидацией либо путь к .py). Статус-строка валидации inline-скриптов
(``has_script_error()``) позволяет диалогу компонента блокировать accept.
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.lib.i18n import _

from .script_context_names import context_names_for
from .script_edit_dialog import ScriptEditDialog, looks_like_script_file
from .script_validation import validate_script_source


class HooksEditor(QWidget):
    """Таблица hook-событий компонента (событие — путь к скрипту)."""

    def __init__(
        self,
        hook_names: list[str],
        hooks: dict | None = None,
        component_type: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._hook_names: list[str] = list(hook_names)
        self._component_type: str = component_type
        self._values: dict[str, str] = {
            name: str((hooks or {}).get(name, "")) for name in self._hook_names
        }

        box = QGroupBox(_("Hooks (event scripts)"))
        layout = QVBoxLayout(box)
        self._table = QTableWidget(len(self._hook_names), 2)
        self._table.setHorizontalHeaderLabels([_("Event"), _("Script / path")])
        self._table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        for row, name in enumerate(self._hook_names):
            name_item = QTableWidgetItem(name)
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self._table.setItem(row, 0, name_item)
            self._table.setItem(row, 1, QTableWidgetItem(self._values[name]))
        self._table.cellDoubleClicked.connect(self._edit_current)
        table_layout = QHBoxLayout()
        table_layout.addWidget(self._table)
        buttons_layout = QVBoxLayout()
        edit_button = QPushButton("…")
        edit_button.setToolTip(_("Edit event script"))
        edit_button.clicked.connect(self._edit_current)
        buttons_layout.addWidget(edit_button)
        clear_button = QPushButton(_("Clear"))
        clear_button.clicked.connect(self._clear_current)
        buttons_layout.addWidget(clear_button)
        buttons_layout.addStretch()
        table_layout.addLayout(buttons_layout)
        layout.addLayout(table_layout)

        self._status_label = QLabel()
        layout.addWidget(self._status_label)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)

    # ------------------------------------------------------------------

    def _edit_current(self, *_args) -> None:
        row = self._table.currentRow()
        if row < 0:
            return
        name = self._hook_names[row]
        item = self._table.item(row, 1)
        dialog = ScriptEditDialog(
            hook_name=name,
            value=item.text() if item is not None else "",
            context_names=context_names_for(self._component_type),
            parent=self,
        )
        if dialog.exec() == ScriptEditDialog.DialogCode.Accepted:
            if item is not None:
                item.setText(dialog.collect())
            self._refresh_status()

    def _refresh_status(self) -> None:
        """Проверить inline-скрипты всех событий; статус в статус-строку.

        Проверяются только inline-значения (не начинаются с существующего
        .py-пути) — путь к файлу валидируется рантаймом при загрузке.
        """
        for row, name in enumerate(self._hook_names):
            item = self._table.item(row, 1)
            value = (item.text() if item is not None else "").strip()
            if not value or looks_like_script_file(value):
                continue
            error = validate_script_source(value)
            if error is not None:
                self._status_label.setText(f"{name}: {error}")
                return
        self._status_label.clear()

    def has_script_error(self) -> bool:
        """Есть ли невалидный inline-скрипт среди назначенных значений."""
        for row in range(len(self._hook_names)):
            item = self._table.item(row, 1)
            value = (item.text() if item is not None else "").strip()
            if not value or looks_like_script_file(value):
                continue
            if validate_script_source(value) is not None:
                return True
        return False

    def _clear_current(self) -> None:
        row = self._table.currentRow()
        item = self._table.item(row, 1) if row >= 0 else None
        if item is not None:
            item.setText("")
        self._refresh_status()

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
