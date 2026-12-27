"""Форма редактирования параметров компонента.

Поля описываются декларативно (FIELD_SPECS по типу компонента):
str -> QLineEdit, int/float -> QSpinBox/QDoubleSpinBox,
bool -> QCheckBox, list[str] -> QLineEdit с разделением по пробелу/запятой.
Сложные секции (не вошедшие в спецификацию) редактируются как JSON
в QPlainTextEdit; невалидный JSON блокирует применение.
"""

import json
from dataclasses import dataclass
from typing import Any, Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.lib.config.component.base.schema import SLIDES_STREAM_HOOK_NAMES
from app.lib.config.component.slides_source.base.schema import (
    SLIDES_SOURCE_HOOK_NAMES,
)
from app.lib.dto.component.beats_stream.timeline.config import TAP_OCTAVE_DEFAULT
from app.lib.i18n import _

from .audio_source_editor import AudioDeviceInput, install_source_device_linkage
from .display_editor import DisplayEditor
from .hooks_editor import HooksEditor
from .path_input import PathInput
from .patterns_editor import PatternsFlowEditor
from .shortcuts_editor import ShortcutsEditor
from .sync_offset_input import SyncOffsetInput
from .tap_octave_editor import TapOctaveEditor


@dataclass
class FieldSpec:
    """Декларация редактируемого поля компонента."""

    key: str
    # "str" | "int" | "float" | "bool" | "strlist" | "path" | "choice"
    # | "device" | "sync_offset"
    kind: str
    label: str
    default: Any = None
    # для kind="path": режим диалога ("dir"|"file") и фильтр имён файлов
    path_mode: str = "file"
    path_filter: str = ""
    # для kind="choice": [(value, label)]
    choices: Optional[list[tuple[str, str]]] = None
    # для kind="strlist": пустое поле сохранять как None, а не как []
    empty_as_none: bool = False


# Поля, редактируемые формой (остальное уходит в JSON-секции).
FIELD_SPECS: dict[str, list[FieldSpec]] = {
    "slides_source_folder": [
        FieldSpec("path", "path", "Slides folder", path_mode="dir"),
        FieldSpec("slides_extensions", "strlist", "Extensions (space-separated)"),
    ],
    "slides_stream": [
        FieldSpec(
            "react_to",
            "strlist",
            "React to sources (empty = all)",
            empty_as_none=True,
        ),
    ],
    "beats_stream_timeline": [
        FieldSpec("bpm", "float", "BPM", default=120.0),
        FieldSpec("ticks_in_beat", "int", "Ticks per beat", default=10),
        FieldSpec(
            "audio_sync",
            "choice",
            "Audio sync",
            default="off",
            choices=[
                ("off", "Off — timeline tempo only"),
                ("tempo", "Tempo — measured BPM, no phase"),
                ("phase", "Phase — measured tempo and phase"),
            ],
        ),
        FieldSpec("sync_offset_ms", "sync_offset", "Sync offset", default=0.0),
    ],
    "audio_stream": [
        FieldSpec(
            "source",
            "choice",
            "Capture source",
            default="synth",
            choices=[
                ("synth", "Synthetic click (test)"),
                ("pulse", "System audio (PulseAudio)"),
                ("wasapi", "System audio (WASAPI loopback)"),
            ],
        ),
        FieldSpec("device", "device", "Capture device"),
        FieldSpec("sensitivity", "float", "Sensitivity", default=1.0),
        FieldSpec("beats_per_pattern", "int", "Beats per pattern", default=4),
        FieldSpec("sample_rate", "int", "Sample rate", default=44100),
        FieldSpec("synth_bpm", "float", "Synth BPM", default=120.0),
        FieldSpec("follow_bpm", "bool", "Follow measured BPM", default=False),
    ],
    "ui_main": [],
    "monitor_logger": [],
    "metadata_json": [
        FieldSpec("path", "path", "Metadata JSON path", path_filter="JSON (*.json)"),
    ],
}

# Ключи, которые форма редактирует специализированными редакторами
# (исключаются из JSON-секции; недопустимо перекрывать FIELD_SPECS).
SPECIAL_EDITORS = "patterns_flow", "overlay"

# beats_stream_timeline: patterns/flow/hooks редактируются таблицей,
# а не JSON-секцией.
PATTERNS_EDITOR_KEYS = ("patterns", "flow", "hooks")

# hook-события по типам компонентов (HooksEditor вместо JSON-секции).
HOOK_NAMES_BY_TYPE: dict[str, list[str]] = {
    "slides_source": SLIDES_SOURCE_HOOK_NAMES,
    "slides_source_folder": SLIDES_SOURCE_HOOK_NAMES,
    "slides_stream": SLIDES_STREAM_HOOK_NAMES,
}

# ui_main: main_window.display и main_window.shortcuts — своими редакторами.


class ComponentEditDialog(QDialog):
    """Редактирование компонента: форма + JSON-секции + имя."""

    def __init__(self, component: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._component = component
        self._ctype = str(component.get("type", ""))
        self.setWindowTitle(_("Component: {}").format(component.get("name", "?")))
        self.new_name: str = component.get("name", "")
        self._json_error: str | None = None
        self._patterns_error: str | None = None
        self._json_keys: list[str] = []
        self._json_edit: QPlainTextEdit | None = None
        self._editor_widgets: dict[str, Any] = {}
        self.result_component: dict[str, Any] = {}

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._name_edit = QLineEdit(self.new_name)
        type_edit = QLineEdit(self._ctype)
        type_edit.setReadOnly(True)
        form.addRow(_("Name:"), self._name_edit)
        form.addRow(_("Type:"), type_edit)

        specs = FIELD_SPECS.get(self._ctype, [])
        edited_keys = {"name", "type"} | {spec.key for spec in specs}
        for spec in specs:
            editor = self._make_editor(spec, component.get(spec.key))
            self._editor_widgets[spec.key] = editor
            form.addRow(f"{_(spec.label)}:", editor)

        # audio_stream: строка device видима для pulse и wasapi (AS2);
        # смена source перечитывает список устройств (set_source)
        source_spec = next(
            (s for s in specs if s.kind == "choice" and s.key == "source"), None
        )
        device_editor = self._editor_widgets.get("device")
        if source_spec is not None and device_editor is not None:
            source_widget = self._editor_widgets["source"]
            initial_source = source_widget.currentData() or component.get(
                "source", "pulse"
            )
            device_editor.set_source(initial_source)
            source_widget.currentIndexChanged.connect(
                lambda _index: device_editor.set_source(source_widget.currentData())
            )
            apply_visibility = install_source_device_linkage(
                form,
                source_widget,
                device_editor,
                visible_for={"pulse", "wasapi"},
            )
            apply_visibility()

        # сложные секции — JSON, кроме специализированных редакторов
        json_sections = {
            key: value for key, value in component.items() if key not in edited_keys
        }
        self._patterns_editor = None
        if self._ctype == "beats_stream_timeline" and any(
            key in json_sections for key in PATTERNS_EDITOR_KEYS
        ):
            self._patterns_editor = PatternsFlowEditor(
                component.get("patterns") or {},
                component.get("flow") or [],
                component.get("hooks") or {},
                self,
            )
            form.addRow(self._patterns_editor)
            json_sections = {
                key: value
                for key, value in json_sections.items()
                if key not in PATTERNS_EDITOR_KEYS
            }

        # tap_octave — таблицей «множитель | вес», а не JSON-секцией.
        # Поле новое, поэтому в старых конфигах его нет: показываем набор
        # дефолтов (как audio_sync: "off"), иначе уровень не настроить из
        # формы. tap_band остаётся в JSON рядом с bpm_min/bpm_max.
        self._tap_octave_editor: TapOctaveEditor | None = None
        self._tap_octave_error: str | None = None
        if self._ctype == "beats_stream_timeline":
            tap_octave = component.get("tap_octave")
            self._tap_octave_editor = TapOctaveEditor(
                (
                    tap_octave
                    if isinstance(tap_octave, dict)
                    else dict(TAP_OCTAVE_DEFAULT)
                ),
                self,
            )
            form.addRow(self._tap_octave_editor)
            json_sections.pop("tap_octave", None)

        # hooks — таблицей для типов с известными событиями
        self._hooks_editor: HooksEditor | None = None
        hook_names = HOOK_NAMES_BY_TYPE.get(self._ctype)
        if hook_names is not None and "hooks" in json_sections:
            self._hooks_editor = HooksEditor(
                hook_names,
                component.get("hooks") or {},
                component_type=self._ctype,
                parent=self,
            )
            form.addRow(self._hooks_editor)
            del json_sections["hooks"]

        # ui_main: display/shortcuts — специализированные редакторы
        self._display_editor: DisplayEditor | None = None
        self._shortcuts_editor: ShortcutsEditor | None = None
        main_window = json_sections.get("main_window")
        if self._ctype == "ui_main" and isinstance(main_window, dict):
            display = main_window.get("display")
            if display is not None:
                self._display_editor = DisplayEditor(display, self)
                form.addRow(self._display_editor)
            shortcuts = main_window.get("shortcuts")
            if shortcuts is not None:
                self._shortcuts_editor = ShortcutsEditor(shortcuts, self)
                form.addRow(self._shortcuts_editor)
            if self._display_editor is not None or self._shortcuts_editor is not None:
                main_window = {
                    key: value
                    for key, value in main_window.items()
                    if (key != "display" or self._display_editor is None)
                    and (key != "shortcuts" or self._shortcuts_editor is None)
                }
                if main_window:
                    json_sections["main_window"] = main_window
                else:
                    del json_sections["main_window"]
        if json_sections:
            form.addRow(QLabel(_("Complex sections (JSON):")))
            self._json_edit = QPlainTextEdit()
            self._json_edit.setPlainText(
                json.dumps(json_sections, indent=2, ensure_ascii=False)
            )
            self._json_edit.setMinimumHeight(180)
            form.addRow(self._json_edit)
            self._json_keys = list(json_sections.keys())
        else:
            self._json_edit = None

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # ------------------------------------------------------------------

    def _make_editor(self, spec: FieldSpec, value: Any) -> QWidget:
        if spec.kind == "int":
            int_editor = QSpinBox()
            int_editor.setRange(-(10**9), 10**9)
            int_editor.setValue(int(value) if value is not None else 0)
            return int_editor
        if spec.kind == "float":
            float_editor = QDoubleSpinBox()
            float_editor.setRange(-(10**9), 10**9)
            float_editor.setDecimals(2)
            float_editor.setValue(float(value) if value is not None else 0.0)
            return float_editor
        if spec.kind == "bool":
            bool_editor = QCheckBox()
            bool_editor.setChecked(bool(value))
            return bool_editor
        if spec.kind == "strlist":
            return QLineEdit(" ".join(value) if isinstance(value, list) else "")
        if spec.kind == "choice":
            combo = QComboBox()
            for choice_value, choice_label in spec.choices or []:
                combo.addItem(_(choice_label), choice_value)
            index = combo.findData(str(value) if value is not None else None)
            combo.setCurrentIndex(index if index >= 0 else 0)
            return combo
        if spec.kind == "device":
            return AudioDeviceInput(str(value) if value else None)
        if spec.kind == "sync_offset":
            return SyncOffsetInput(float(value) if value is not None else 0.0)
        if spec.kind == "path":
            return PathInput(
                str(value) if value is not None else "",
                mode=spec.path_mode,
                name_filter=spec.path_filter,
            )
        return QLineEdit(str(value) if value is not None else "")

    def _collect_form(self) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for spec in FIELD_SPECS.get(self._ctype, []):
            editor = self._editor_widgets[spec.key]
            if spec.kind == "int":
                values[spec.key] = editor.value()
            elif spec.kind == "float":
                values[spec.key] = editor.value()
            elif spec.kind == "bool":
                values[spec.key] = editor.isChecked()
            elif spec.kind == "strlist":
                items = list(editor.text().replace(",", " ").split())
                if not items and spec.empty_as_none:
                    values[spec.key] = None
                else:
                    values[spec.key] = items
            elif spec.kind == "choice":
                values[spec.key] = editor.currentData()
            elif spec.kind == "device":
                values[spec.key] = editor.value()
            elif spec.kind == "sync_offset":
                values[spec.key] = float(editor.value())
            elif spec.kind == "path":
                values[spec.key] = editor.text()
            else:
                values[spec.key] = editor.text()
        return values

    def _collect_json(self) -> dict[str, Any] | None:
        if self._json_edit is None or not self._json_keys:
            return {}
        try:
            data = json.loads(self._json_edit.toPlainText())
        except json.JSONDecodeError as error:
            self._json_error = str(error)
            return None
        if not isinstance(data, dict):
            self._json_error = "Expected a JSON object"
            return None
        self._json_error = None
        return data

    def _accept(self) -> None:
        name = self._name_edit.text().strip()
        if not name:
            self._name_edit.setFocus()
            return
        json_sections = self._collect_json()
        if json_sections is None:
            assert self._json_edit is not None  # JSON был и ошибка парса
            self._json_edit.setFocus()
            return
        if self._patterns_editor is not None:
            collected = self._patterns_editor.collect()
            if collected["error"]:
                self._patterns_error = collected["error"]
                return
            json_sections.update(
                patterns=collected["patterns"],
                flow=collected["flow"],
                hooks=collected["hooks"],
            )
        if self._tap_octave_editor is not None:
            collected = self._tap_octave_editor.collect()
            if collected["error"]:
                self._tap_octave_error = collected["error"]
                self._tap_octave_editor.setFocus()
                return  # кривой множитель/вес — accept заблокирован
            json_sections["tap_octave"] = collected["tap_octave"]
        if self._hooks_editor is not None:
            if self._hooks_editor.has_script_error():
                self._hooks_editor.setFocus()
                return  # невалидный inline-скрипт — accept заблокирован
            json_sections["hooks"] = self._hooks_editor.collect()
        if self._display_editor is not None or self._shortcuts_editor is not None:
            main_window = dict(
                json_sections.get("main_window")
                or self._component.get("main_window")
                or {}
            )
            if self._display_editor is not None:
                main_window["display"] = self._display_editor.collect()
            if self._shortcuts_editor is not None:
                main_window["shortcuts"] = self._shortcuts_editor.collect()
            json_sections["main_window"] = main_window
        self.new_name = name
        self.result_component = dict(self._component)
        self.result_component["name"] = name
        self.result_component.update(self._collect_form())
        self.result_component.update(json_sections)
        self.accept()


__all__ = [
    "ComponentEditDialog",
    "FieldSpec",
    "FIELD_SPECS",
    "PathInput",
]
