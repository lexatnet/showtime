"""Редактор display-настроек ui_main: масштабирование и фон.

Правит main_window.display компонента: scale_mode (combo из
MainUIDisplayScaleMode), background_color, blur_radius.
Остальные ключи display сохраняются без изменений.
"""

from typing import Any

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from app.lib.dto.component.ui.main.config import MainUIDisplayScaleMode
from app.lib.i18n import _

_SCALE_MODES = [mode.value for mode in MainUIDisplayScaleMode]


class DisplayEditor(QWidget):
    """Форма main_window.display: scale_mode / background_color / blur."""

    def __init__(self, display: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        display = display or {}
        self._extra: dict[str, Any] = {
            key: value
            for key, value in display.items()
            if key not in ("scale_mode", "background_color", "blur_radius")
        }

        box = QGroupBox(_("Display"))
        form = QFormLayout(box)

        self._scale_combo = QComboBox()
        for mode in _SCALE_MODES:
            self._scale_combo.addItem(mode, mode)
        current = str(display.get("scale_mode", ""))
        if current in _SCALE_MODES:
            self._scale_combo.setCurrentText(current)
        form.addRow(_("Scaling:"), self._scale_combo)

        self._color_edit = QLineEdit(str(display.get("background_color", "")))
        self._color_edit.setPlaceholderText("#000000")
        form.addRow(_("Background color:"), self._color_edit)

        self._blur_spin = QDoubleSpinBox()
        self._blur_spin.setRange(0.0, 1000.0)
        self._blur_spin.setDecimals(1)
        self._blur_spin.setValue(float(display.get("blur_radius", 0.0) or 0.0))
        form.addRow(_("Blur radius:"), self._blur_spin)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(box)
        outer.addLayout(row)

    def collect(self) -> dict:
        """Собрать display: выбранные поля + сохранённые прочие ключи."""
        result: dict[str, Any] = dict(self._extra)
        result["scale_mode"] = self._scale_combo.currentText()
        color = self._color_edit.text().strip()
        if color:
            result["background_color"] = color
        result["blur_radius"] = self._blur_spin.value()
        return result


__all__ = [
    "DisplayEditor",
]
