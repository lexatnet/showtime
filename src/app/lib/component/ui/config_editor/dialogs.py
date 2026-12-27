"""Диалоги редактора: добавление/редактирование компонента.

Каркас форм: простые поля общего назначения по типу компонента.
Сложные секции (ui_main overlay, timeline patterns) редактируются
в отдельной итерации.
"""

from typing import Any

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from app.lib.dto.component.beats_stream.timeline.config import TAP_OCTAVE_DEFAULT
from app.lib.dto.component.component_type import ComponentType
from app.lib.i18n import _

# подписи типов для выбора
_TYPE_LABELS: dict[str, str] = {
    ComponentType.SLIDES_SOURCE_FOLDER.value: "slides_source_folder — slides source from a folder",
    ComponentType.SLIDES_STREAM.value: "slides_stream — slides stream",
    ComponentType.BEATS_STREAM_TIMELINE.value: "beats_stream_timeline — beat stream with timeline",
    ComponentType.AUDIO_STREAM.value: "audio_stream — beat stream from audio (aubio)",
    ComponentType.UI_MAIN.value: "ui_main — main window",
    ComponentType.MONITOR_LOGGER.value: "monitor_logger — monitor logger",
    ComponentType.METADATA_JSON.value: "metadata_json — JSON metadata",
}

# поля по умолчанию для нового компонента типа
_DEFAULT_FIELDS: dict[str, dict[str, Any]] = {
    ComponentType.SLIDES_SOURCE_FOLDER.value: {
        "path": ".",
        "slides_extensions": ["jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif"],
    },
    ComponentType.SLIDES_STREAM.value: {"hooks": {}, "react_to": None},
    ComponentType.BEATS_STREAM_TIMELINE.value: {
        "bpm": 120.0,
        "ticks_in_beat": 10,
        "audio_sync": "off",
        "sync_offset_ms": 0.0,
        "tap_octave": dict(TAP_OCTAVE_DEFAULT),
        "tap_band": 0.10,
        "patterns": {},
        "flow": [],
        "hooks": {},
    },
    ComponentType.UI_MAIN.value: {},
    ComponentType.MONITOR_LOGGER.value: {},
    ComponentType.METADATA_JSON.value: {"path": "metadata.json"},
    ComponentType.AUDIO_STREAM.value: {
        "sensitivity": 1.0,
        "beats_per_pattern": 4,
        "sample_rate": 44100,
        "source": "synth",
        "synth_bpm": 120.0,
        # квант выдачи стрима: для фазовой привязки нужен 10, а не дефолтные 30
        "latency_msec": 30,
        "follow_bpm": False,
    },
}


class AddComponentDialog(QDialog):
    """Выбор типа и имени нового компонента."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_("Add component"))
        self.component: dict[str, Any] | None = None

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._name_edit = QLineEdit()
        self._type_combo = QComboBox()
        for value, label in _TYPE_LABELS.items():
            self._type_combo.addItem(_(label), value)
        form.addRow(_("Name:"), self._name_edit)
        form.addRow(_("Type:"), self._type_combo)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        name = self._name_edit.text().strip()
        if not name:
            self._name_edit.setFocus()
            return
        ctype = self._type_combo.currentData()
        component: dict[str, Any] = {"name": name, "type": ctype}
        component.update(_DEFAULT_FIELDS.get(ctype, {}))
        self.component = component
        self.accept()


class EditComponentDialog(QDialog):
    """Редактирование компонента. Каркас: имя (+ тип, read-only).

    Сложные секции исходного компонента сохраняются без изменений.
    """

    def __init__(self, component: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(_("Edit: {}").format(component.get("name", "?")))
        self.new_name: str = component.get("name", "")
        self._original_name = self.new_name

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._name_edit = QLineEdit(self.new_name)
        type_edit = QLineEdit(str(component.get("type", "")))
        type_edit.setReadOnly(True)
        form.addRow(_("Name:"), self._name_edit)
        form.addRow(_("Type:"), type_edit)
        layout.addLayout(form)
        self._info = None

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        name = self._name_edit.text().strip()
        if not name:
            self._name_edit.setFocus()
            return
        self.new_name = name
        self.accept()


__all__ = [
    "AddComponentDialog",
    "EditComponentDialog",
]
