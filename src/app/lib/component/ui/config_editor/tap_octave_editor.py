"""Редактор tap_octave битстрима: таблица «множитель | вес».

Ключ — множитель порядка темпа натуральной дробью ("1/2", "3"), значение —
его вес в скоринге выбора уровня. Проверки те же, что у схемы конфига:
`parse_octave_map` из Qt-free `app/lib/audio/tempo_octave.py` (кривая дробь,
вес ≤ 0, дубль после приведения к несократимой дроби, пустой набор) плюс
обязательный множитель 1. Ошибка блокирует применение формы.
"""

import math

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

from app.lib.audio.tempo_octave import NEUTRAL_FACTOR, parse_factor, parse_octave_map
from app.lib.i18n import _


class TapOctaveEditor(QWidget):
    """Таблица множителей порядка темпа с весами."""

    # выше этого числа строк таблица прокручивается, а не растёт
    MAX_VISIBLE_ROWS = 8

    def __init__(self, tap_octave: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        self._initial: dict = dict(tap_octave or {})

        layout = QVBoxLayout(self)
        box = QGroupBox(_("Tempo order"))
        box_layout = QVBoxLayout(box)
        hint = QLabel(
            _(
                "Multiplier — a natural fraction (1/2, 3, not 0.5). "
                "A bigger weight makes the level preferred; "
                "1 means the tap level is right."
            )
        )
        hint.setWordWrap(True)
        box_layout.addWidget(hint)

        self._table = QTableWidget(0, 2)
        self._table.setHorizontalHeaderLabels([_("Multiplier"), _("Weight")])
        self._table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        box_layout.addWidget(self._table)

        buttons = QHBoxLayout()
        add_btn = QPushButton(_("Add"))
        add_btn.clicked.connect(self._add_row)
        remove_btn = QPushButton(_("Delete"))
        remove_btn.clicked.connect(self._remove_row)
        buttons.addWidget(add_btn)
        buttons.addWidget(remove_btn)
        buttons.addStretch()
        box_layout.addLayout(buttons)
        layout.addWidget(box)

        for key, weight in self._initial.items():
            self._append_row(str(key), weight)
        self._refresh_table_height()

    # --------------------------- таблица --------------------------------

    def _append_row(self, key: str, weight) -> None:
        row = self._table.rowCount()
        self._table.insertRow(row)
        self._table.setItem(row, 0, QTableWidgetItem(key))
        self._table.setItem(row, 1, QTableWidgetItem(f"{float(weight):g}"))

    def _refresh_table_height(self) -> None:
        """Высота таблицы по числу строк: дефолтный набор виден целиком.

        Форма сжимает таблицы под свой размер, поэтому без минимума строки
        уезжают под прокрутку. Выше `MAX_VISIBLE_ROWS` таблица прокручивается.
        """
        rows = min(max(self._table.rowCount(), 1), self.MAX_VISIBLE_ROWS)
        header = self._table.horizontalHeader().sizeHint().height()
        row_height = self._table.verticalHeader().defaultSectionSize()
        frame = 2 * self._table.frameWidth()
        self._table.setMinimumHeight(header + rows * row_height + frame)

    def _add_row(self) -> None:
        self._append_row("", 1.0)
        self._refresh_table_height()
        self._table.setCurrentCell(self._table.rowCount() - 1, 0)

    def _remove_row(self) -> None:
        row = self._table.currentRow()
        if row >= 0:
            self._table.removeRow(row)
            self._refresh_table_height()

    def _rows(self) -> list[tuple[str, str]]:
        """(множитель, вес) построчно; пустые ячейки — пустые строки."""
        rows: list[tuple[str, str]] = []
        for row in range(self._table.rowCount()):
            key_item = self._table.item(row, 0)
            weight_item = self._table.item(row, 1)
            rows.append(
                (
                    key_item.text().strip() if key_item is not None else "",
                    weight_item.text().strip() if weight_item is not None else "",
                )
            )
        return rows

    # --------------------------- сборка ---------------------------------

    def collect(self) -> dict:
        """Собрать ``tap_octave`` из таблицы.

        Returns:
            ``{"tap_octave": {множитель: вес}, "error": str | None}``;
            ключи в каноническом виде, строки отсортированы по значению
            дроби. При ошибке возвращается исходный словарь компонента.
        """
        error: str | None = None
        raw: dict[str, float] = {}
        for index, (key, weight_text) in enumerate(self._rows(), start=1):
            if not key and not weight_text:
                continue
            if not key:
                error = _("Row {}: the multiplier is empty").format(index)
                break
            try:
                parse_factor(key)
            except ValueError:
                error = _(
                    "Multiplier «{}» is not a natural fraction (use 1/2, 3, not 0.5)"
                ).format(key)
                break
            try:
                weight = float(weight_text.replace(",", ".")) if weight_text else 1.0
            except ValueError:
                error = _("Multiplier «{}»: weight «{}» is not a number").format(
                    key, weight_text
                )
                break
            if not (weight > 0.0) or math.isinf(weight):
                error = _("Multiplier «{}»: the weight must be positive").format(key)
                break
            raw[key] = weight

        weights = None
        if error is None and not raw:
            error = _("Add at least one multiplier")
        if error is None:
            try:
                weights = parse_octave_map(raw)
            except ValueError as exc:
                # дубль уровня или иная несостыковка, которую ловит схема
                error = str(exc)
        if error is None and weights is not None and NEUTRAL_FACTOR not in weights:
            error = _("Multiplier 1 is required (it keeps the detected level)")

        if error is not None or weights is None:
            return {"tap_octave": self._initial, "error": error}
        return {
            "tap_octave": {
                str(factor): weight for factor, weight in sorted(weights.items())
            },
            "error": None,
        }


__all__ = [
    "TapOctaveEditor",
]
