"""Выбор устройства захвата audio_stream в редакторе (этап AS2).

Combo-редактор устройства PulseAudio: список из list_pulse_sources()
(мониторы и микрофоны, «(default)» = None), обновление по кнопке.
Опрос pactl выполняется в worker-потоке (AsyncTask) — открытие диалога
и нажатие «Обновить» не блокируют UI. Пустой список/проблема показываются
подсказкой; имя можно вписать вручную (combo editable).
"""

from typing import Callable, Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.lib.component.audio_stream.audio_sources import (
    ProbeResult,
    PulseSourcesResult,
    list_capture_sources,
    probe_capture,
)
from app.lib.i18n import _
from app.lib.util.async_task import AsyncTask

_DEFAULT_DATA = "__default__"  # data пункта «(default)» (None -> data str)


class AudioDeviceInput(QWidget):
    """Выбор устройства захвата: combo (editable) + обновление + подсказка."""

    def __init__(
        self,
        value: Optional[str],
        source: str = "pulse",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._value: Optional[str] = value
        self._source = source  # pulse | wasapi — путь списка устройств и пробы
        self._task: Optional[AsyncTask] = None
        self._probe_task: Optional[AsyncTask] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        row = QHBoxLayout()
        self._combo = QComboBox(self)
        self._combo.setEditable(True)
        self._combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._combo.addItem(_("(default)"), _DEFAULT_DATA)
        if value:
            self._combo.setCurrentText(value)
        self._combo.currentIndexChanged.connect(self._on_index_changed)
        row.addWidget(self._combo, 1)

        refresh_button = QToolButton(self)
        refresh_button.setText(_("Refresh"))
        refresh_button.setToolTip(_("Re-read the PulseAudio source list"))
        refresh_button.clicked.connect(self.refresh)
        self._refresh_button = refresh_button
        row.addWidget(refresh_button)

        self._probe_button = QToolButton(self)
        self._probe_button.setText(_("Test"))
        self._probe_button.setToolTip(_("2-second test capture of the chosen device"))
        self._probe_button.clicked.connect(self.run_probe)
        row.addWidget(self._probe_button)
        layout.addLayout(row)

        self._hint = QLabel("", self)
        self._hint.setWordWrap(True)
        self._hint.setVisible(False)
        layout.addWidget(self._hint)

        self.refresh()

    # --------------------------- значение ---------------------------

    def value(self) -> Optional[str]:
        """Текущее устройство: None — «(default)» или пустой текст."""
        text = self._combo.currentText().strip()
        if not text or text == _("(default)"):
            return None
        return text

    def set_value(self, value: Optional[str]) -> None:
        self._value = value
        if value is None:
            index = self._combo.findData(_DEFAULT_DATA)
            self._combo.setCurrentIndex(index if index >= 0 else 0)
        else:
            self._combo.setCurrentText(value)

    # --------------------------- обновление ---------------------------

    def set_source(self, source: str) -> None:
        """Сменить источник захвата (combo source): перечитать список."""
        if source == self._source:
            return
        self._source = source
        self.refresh()

    def refresh(self) -> None:
        """Перечитать список источников в worker-потоке."""
        if self._source == "wasapi":
            self._hint.setText(_("Reading the WASAPI capture device list…"))
        else:
            self._hint.setText(_("Reading the PulseAudio source list…"))
        self._hint.setVisible(True)
        current = self._source
        if current == "wasapi":
            refresh_tooltip = _("Re-read the WASAPI capture device list")
        else:
            refresh_tooltip = _("Re-read the PulseAudio source list")
        self._refresh_button.setToolTip(refresh_tooltip)
        self._task = AsyncTask(lambda: list_capture_sources(current))
        self._task.on_finished(self._apply_result)
        self._task.on_failed(self._apply_failure)
        self._task.run()

    def _apply_result(self, result) -> None:
        if not isinstance(result, PulseSourcesResult):
            return
        keep = self.value()
        self._combo.blockSignals(True)
        self._combo.clear()
        self._combo.addItem(_("(default)"), _DEFAULT_DATA)
        monitors = [s for s in result.sources if s.is_monitor]
        inputs = [s for s in result.sources if not s.is_monitor]
        if monitors:
            self._combo.insertSeparator(self._combo.count())
            for source in monitors:
                self._combo.addItem(source.description, source.name)
        if inputs:
            self._combo.insertSeparator(self._combo.count())
            for source in inputs:
                self._combo.addItem(source.description, source.name)
        self._combo.blockSignals(False)
        if keep:
            self._combo.setCurrentText(keep)
        else:
            index = self._combo.findData(_DEFAULT_DATA)
            self._combo.setCurrentIndex(index if index >= 0 else 0)
        self._show_hint(result.problem)

    def _apply_failure(self, error: Exception) -> None:
        self._show_hint(str(error))

    # --------------------------- пробный захват ---------------------------

    def run_probe(self) -> None:
        """2-секундный пробный захват выбранного устройства (AS3)."""
        device = self.value()
        self._probe_button.setEnabled(False)
        self._hint.setText(_("Capturing for 2 seconds…"))
        self._hint.setVisible(True)
        self._probe_task = AsyncTask(
            lambda: probe_capture(device, source=self._source)
        )  # noqa: B023  device фиксируется локально на вызов
        self._probe_task.on_finished(self._apply_probe_result)
        self._probe_task.on_failed(self._apply_failure)
        self._probe_task.run()

    def _apply_probe_result(self, result) -> None:
        self._probe_button.setEnabled(True)
        if not isinstance(result, ProbeResult):
            return
        if result.status == "signal":
            self._hint.setText(
                _("Signal OK (max amplitude {:.2f})").format(result.max_amplitude)
            )
        elif result.status == "silence":
            self._hint.setText(_("Silence: {}").format(result.message))
        else:
            self._hint.setText(_("Capture error: {}").format(result.message))
        self._hint.setVisible(True)

    def _show_hint(self, problem: Optional[str]) -> None:
        if problem:
            self._hint.setText(
                _("Source list unavailable: {}. The name can be typed manually").format(
                    problem
                )
            )
            self._hint.setVisible(True)
        else:
            self._hint.setVisible(False)

    def _on_index_changed(self, _index: int) -> None:
        pass  # значение читается value() при применении формы


def install_source_device_linkage(
    form,  # QFormLayout
    source_combo: QComboBox,
    device_row_widget: QWidget,
    visible_for: set[str],
) -> Callable[[], None]:
    """Показывать строку device только для выбранных значений source.

    Возвращает колбэк немедленного применения видимости (для начального
    состояния после построения формы).
    """

    def apply() -> None:
        visible = source_combo.currentData() in visible_for
        try:
            form.setRowVisible(device_row_widget, visible)
        except AttributeError:  # Qt < 6.4
            device_row_widget.setVisible(visible)

    # pylint: disable-next=no-member
    source_combo.currentIndexChanged.connect(lambda _index: apply())
    return apply
