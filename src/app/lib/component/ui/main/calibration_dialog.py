"""Диалог калибровки задержки захвата: измерение, приём и сброс (этап 6b).

Логики измерений здесь нет — диалог показывает состояние и передаёт команды:

- прогон кликов — ``audio.calibration_run.run_calibration`` (тот же путь, что
  у ``showtime --calibrate``: клики в текущий выход, захват монитора тем же
  ``latency_msec``, датировка прихода скользящей моделью);
- «эффективное значение и источник» — ``latency_calibration.capture_latency_state``
  (``config`` / ``calibration`` / ``foreign_device`` / ``default``);
- запись профиля — ``calibration_overlay.save_profile``, сброс —
  ``remove_profile``; пользовательский конфиг не трогается никогда, потому что
  калибровка пер-устройство и машинная.

Принятое значение сразу применяется к работающему ``audio_stream``
(``capture_latency_ms`` читается на каждом бите), поэтому следующий
распознанный бит считается уже с новой поправкой — иначе пришлось бы
перезапускать приложение, а цифру нельзя было бы проверить на слух.

Диалог не знает ни про компоненты, ни про каналы: на вход получает
:class:`CalibrationTarget`, собранный UI-компонентом.
"""

import json
import logging
import threading
from dataclasses import dataclass, replace
from datetime import datetime

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Signal

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.lib.audio.calibration_cli import find_audio_stream_component
from app.lib.audio.calibration_overlay import (
    device_properties,
    load_profiles,
    overlay_file,
    overlay_path,
    remove_profile,
    resolve_device_id,
    save_profile,
)
from app.lib.audio.calibration_run import (
    CalibrationRunResult,
    CalibrationSettings,
    run_calibration,
)
from app.lib.audio.latency_calibration import (
    SPREAD_WARN_MS,
    CalibrationProfile,
    CalibrationSummary,
    CaptureLatencyState,
    capture_latency_state,
    is_bluetooth_device,
    make_profile,
)
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.i18n import _

logger = logging.getLogger(__name__)

# шаг кнопок подкрутки: тот же, что у визуального трима таймлайна
# (подписи кнопок — те же msgid «Late (+5 ms)» / «Early (−5 ms)»)
TRIM_STEP_MS = 5

# группы источников для строки погрешности: где платформа отдаёт T_out/T_cap
_PLATFORM_HINT = {
    "pulse": "Platform latency API is not available on PipeWire's pulse layer: "
    "the result carries the output buffer, error up to one graph quantum.",
    "wasapi": "WASAPI reports the capture latency itself: the result is "
    "accurate to about 1 ms.",
    "synth": "The synth source has no sound path — nothing to calibrate.",
}


@dataclass(frozen=True)
class CalibrationTarget:
    """Что калибровать: компонент, устройство и значение из файла конфига.

    ``config_value`` — число из ФАЙЛА конфига, а не из загруженного DTO:
    overlay при загрузке уже мог записать в конфиг измеренное значение, и
    тогда источник выглядел бы «из конфига» (а принять его в overlay значило
    бы закрепить). ``default_ms`` — дефолт по типу источника на случай, когда
    ни конфиг, ни калибровка значения не дают.
    """

    component_name: str
    settings: CalibrationSettings
    device_id: str
    config_value: float | None
    default_ms: float
    config_path: str | None


def config_value_from_file(
    config_path: str | None, component_name: str | None = None
) -> float | None:
    """``capture_latency_ms`` из файла конфига (None — поле пустое/не читается)."""
    if not config_path:
        return None
    try:
        with open(config_path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError) as error:
        logger.warning("calibration: config %s unreadable: %s", config_path, error)
        return None
    component = find_audio_stream_component(data, component_name)
    if component is None:
        return None
    value = component.get("capture_latency_ms")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def build_target(
    config: AudioStreamComponentConfig,
    config_path: str | None,
    default_ms: float,
) -> CalibrationTarget:
    """Собрать :class:`CalibrationTarget` из конфига ``audio_stream``."""
    return CalibrationTarget(
        component_name=config.name,
        settings=CalibrationSettings(
            source=config.source,
            device=config.device,
            sample_rate=config.sample_rate,
            latency_msec=config.latency_msec,
        ),
        device_id=resolve_device_id(config.source, config.device),
        config_value=config_value_from_file(config_path, config.name),
        default_ms=default_ms,
        config_path=config_path,
    )


class CalibrationDialog(QDialog):
    """Калибровка задержки захвата: состояние, прогон, таблица, приём/сброс.

    Зависимости подменяемы (прогон, чтение/запись overlay, применение к
    работающему компоненту) — так диалог проверяется offscreen без звука и
    без реального audio_stream.
    """

    #: результат прогона из фонового потока (объект CalibrationRunResult)
    signal_measured = Signal(object)
    #: прогон не удался: текст ошибки
    signal_failed = Signal(str)

    def __init__(
        self,
        target: CalibrationTarget,
        *,
        parent: QWidget | None = None,
        runner=run_calibration,
        profiles_loader=load_profiles,
        saver=save_profile,
        remover=remove_profile,
        applier=None,
        properties_loader=None,
    ) -> None:
        """Построить диалог по цели калибровки.

        Args:
            target: компонент, устройство, значение из файла, дефолт.
            parent: родительское окно.
            runner: прогон калибровки (подмена в тестах и пробах).
            profiles_loader: чтение профилей overlay.
            saver: запись профиля в overlay.
            remover: удаление профиля из overlay.
            applier: применение значения к работающему компоненту
                (``None`` — значение только записывается в overlay).
            properties_loader: свойства устройства из ``pactl`` (``None`` —
                ``calibration_overlay.device_properties``): по ним видно, что
                устройство bluetooth даже при нейтральном имени.
        """
        super().__init__(parent)
        self._target = target
        self._runner = runner
        self._profiles_loader = profiles_loader
        self._saver = saver
        self._remover = remover
        self._applier = applier
        self._properties_loader = properties_loader or device_properties
        self._result: CalibrationRunResult | None = None
        self._trim_ms: int = 0
        self._running = False
        self._value: float | None = None
        self._origin = "default"

        self.setWindowTitle(_("Capture latency calibration"))
        self.setObjectName("calibration_dialog")
        self.signal_measured.connect(self._on_measured)
        self.signal_failed.connect(self._on_failed)

        self._build_ui()
        # ширина под таблицу: с Stretch-колонками в узком диалоге заголовки
        # «Submitted, ms» обрезаются, и таблица перестаёт читаться
        self.setMinimumWidth(560)
        self.resize(620, 600)
        self._refresh_state()

    # --- состояние -----------------------------------------------------

    @property
    def target(self) -> CalibrationTarget:
        """Цель калибровки (компонент, устройство, путь конфига)."""
        return self._target

    @property
    def run_result(self) -> CalibrationRunResult | None:
        """Последний прогон (``None`` — ещё не мерили)."""
        return self._result

    @property
    def origin(self) -> str:
        """Источник эффективного значения: config/calibration/foreign_device/default."""
        return self._origin

    @property
    def accepted_value(self) -> float | None:
        """Значение, которое уйдёт в overlay: измеренное плюс подкрутка."""
        if self._result is None or self._result.summary is None:
            return None
        return self._result.summary.t_cap_ms + self._trim_ms

    def _build_ui(self) -> None:
        """Собрать виджеты диалога (лейблы состояния, таблица, кнопки)."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        layout.addWidget(self._label(_("Component"), self._target.component_name))
        settings = self._target.settings
        layout.addWidget(
            self._label(
                _("Source"),
                settings.source
                + (
                    f", device {self._target.device_id}"
                    if self._target.device_id
                    else ""
                ),
            )
        )
        layout.addWidget(
            self._label(
                _("Buffer quantum"),
                _("{value} ms (latency_msec)").format(value=settings.latency_msec),
            )
        )

        self.state_label = QLabel("")
        self.state_label.setObjectName("calibration_state")
        self.state_label.setWordWrap(True)
        layout.addWidget(self.state_label)

        self.warning_label = QLabel("")
        self.warning_label.setObjectName("calibration_warning")
        self.warning_label.setWordWrap(True)
        layout.addWidget(self.warning_label)

        platform_hint = _PLATFORM_HINT.get(settings.source) or _PLATFORM_HINT["pulse"]
        self.platform_label = QLabel(_(platform_hint))
        self.platform_label.setObjectName("calibration_platform")
        self.platform_label.setWordWrap(True)
        layout.addWidget(self.platform_label)

        buttons = QHBoxLayout()
        self.measure_button = QPushButton(_("Measure"))
        self.measure_button.setObjectName("calibration_measure")
        self.measure_button.clicked.connect(self._measure)
        buttons.addWidget(self.measure_button)

        buttons.addStretch(1)
        self.trim_late_button = QPushButton(_("Late (+5 ms)"))
        self.trim_late_button.clicked.connect(lambda: self._trim(TRIM_STEP_MS))
        buttons.addWidget(self.trim_late_button)
        self.trim_early_button = QPushButton(_("Early (−5 ms)"))
        self.trim_early_button.clicked.connect(lambda: self._trim(-TRIM_STEP_MS))
        buttons.addWidget(self.trim_early_button)
        layout.addLayout(buttons)

        self.table = QTableWidget(0, 4, self)
        self.table.setObjectName("calibration_table")
        self.table.setHorizontalHeaderLabels(
            [
                _("#"),
                _("Submitted, ms"),
                _("Arrival, ms"),
                _("Round trip, ms"),
            ]
        )
        header = self.table.horizontalHeader()
        assert header is not None
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        vertical = self.table.verticalHeader()
        assert vertical is not None
        vertical.setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        # восемь кликов по умолчанию должны влезать без прокрутки
        self.table.setMinimumHeight(230)
        layout.addWidget(self.table)

        self.summary_label = QLabel("")
        self.summary_label.setObjectName("calibration_summary")
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        actions = QHBoxLayout()
        self.apply_button = QPushButton(_("Apply"))
        self.apply_button.setObjectName("calibration_apply")
        self.apply_button.setProperty("class", "primary")
        self.apply_button.clicked.connect(self._accept_measurement)
        actions.addWidget(self.apply_button)

        self.reset_button = QPushButton(_("Reset to default"))
        self.reset_button.setObjectName("calibration_reset")
        self.reset_button.clicked.connect(self._reset)
        actions.addWidget(self.reset_button)

        actions.addStretch(1)
        close_button = QPushButton(_("Close"))
        close_button.clicked.connect(self.reject)
        actions.addWidget(close_button)
        layout.addLayout(actions)

        # у synth звукового пути нет: мерить нечего (как и в CLI)
        if self._target.settings.source == "synth":
            self.measure_button.setEnabled(False)
        self._update_buttons()

    @staticmethod
    def _label(caption: str, value: str) -> QLabel:
        """QLabel вида «Подпись: значение» с переносом длинных путей."""
        label = QLabel(f"{caption}: {value}")
        label.setWordWrap(True)
        return label

    def _update_buttons(self) -> None:
        """Включить/выключить кнопки по состоянию (прогон, результат, путь)."""
        writable = bool(self._target.config_path)
        can_apply = self.accepted_value is not None and writable and not self._running
        self.apply_button.setEnabled(can_apply)
        self.trim_late_button.setEnabled(can_apply)
        self.trim_early_button.setEnabled(can_apply)
        self.reset_button.setEnabled(writable and not self._running)
        self.measure_button.setEnabled(
            not self._running and self._target.settings.source != "synth"
        )

    def _refresh_state(self) -> None:
        """Перечитать overlay и показать эффективное значение с источником."""
        profiles: list[CalibrationProfile] = []
        if self._target.config_path:
            path = overlay_file(self._target.config_path)
            if path is not None:
                profiles = self._profiles_loader(path)
        state = capture_latency_state(
            self._target.config_value,
            profiles,
            self._target.device_id,
            default_ms=self._target.default_ms,
        )
        if state.origin == "calibration" and not is_bluetooth_device(
            self._target.device_id
        ):
            # свойства pactl — subprocess, поэтому спрашиваем только когда
            # применяется своя калибровка и имя устройства нейтральное
            state = capture_latency_state(
                self._target.config_value,
                profiles,
                self._target.device_id,
                default_ms=self._target.default_ms,
                device_properties=self._properties_loader(self._target.device_id),
            )
        self._value = state.value
        self._origin = state.origin
        self.state_label.setText(self._describe_state(state))
        warnings: list[str] = []
        if state.is_unstable and state.profile is not None:
            warnings.append(
                _(
                    "The measurement is unstable (spread {spread} ms > {limit} ms): "
                    "repeat it in silence. The value is applied as is."
                ).format(
                    spread=f"{state.profile.spread_ms:.2f}",
                    limit=f"{SPREAD_WARN_MS:.2f}",
                )
            )
        if state.is_bluetooth:
            warnings.append(
                _(
                    "Bluetooth device: the latency drifts by tens of ms, phase sync "
                    "is of little use here. The value is applied as is."
                )
            )
        if state.origin == "foreign_device":
            foreign = ", ".join(sorted({item.device_id for item in profiles}))
            warnings.append(
                _(
                    "The calibration was measured on another device ({devices}); "
                    "the default by source type is used."
                ).format(devices=foreign)
            )
        if state.origin == "config":
            warnings.append(
                _(
                    "An explicit capture_latency_ms in the config wins over the calibration file."
                )
            )
        if not self._target.config_path:
            warnings.append(
                _("The config path is unknown: the measurement cannot be saved.")
            )
        self.warning_label.setText("\n".join(warnings))
        self.warning_label.setVisible(bool(warnings))

    def _describe_state(self, state: CaptureLatencyState) -> str:
        """Строка «эффективное значение и источник» из общего состояния.

        Данные (значение, источник, метод, разброс) собирает
        ``capture_latency_state`` — то же состояние используют CLI и лог;
        здесь только перевод строки.
        """
        if state.origin == "config" and state.value is not None:
            return _("From the config: {value} ms").format(value=f"{state.value:.2f}")
        profile = state.profile
        if state.origin == "calibration" and profile is not None:
            return _(
                "From the calibration file: {value} ms "
                "(method {method}, measured {when}, spread {spread} ms)"
            ).format(
                value=f"{profile.capture_latency_ms:.2f}",
                method=profile.method,
                when=profile.measured_at or "—",
                spread=f"{profile.spread_ms:.2f}",
            )
        return _("Default by source type: {value} ms").format(
            value=f"{self._target.default_ms:.2f}"
        )

    # --- прогон --------------------------------------------------------

    def _measure(self) -> None:
        """Запустить прогон калибровки в фоновом потоке (GUI не замирает)."""
        if self._running:
            return
        self._running = True
        self._update_buttons()
        self.summary_label.setText(
            _(
                "Measuring: {clicks} clicks through the current output — keep silence."
            ).format(clicks=self._target.settings.clicks)
        )
        settings = replace(self._target.settings)
        threading.Thread(
            target=self._run_in_thread, args=(settings,), daemon=True
        ).start()

    def _run_in_thread(self, settings: CalibrationSettings) -> None:
        """Тело фонового потока: прогон и доставка результата в GUI-поток."""
        try:
            result = self._runner(settings)
        except (OSError, RuntimeError, ValueError) as error:
            logger.warning("calibration run failed: %s", error)
            self.signal_failed.emit(str(error))
            return
        self.signal_measured.emit(result)

    def _on_measured(self, result: CalibrationRunResult) -> None:
        """Принять результат прогона: таблица, итог, включение «Принять»."""
        self._running = False
        self._result = result
        self._trim_ms = 0
        self._fill_table(result)
        summary = result.summary
        if summary is None:
            self.summary_label.setText(
                _("The measurement did not add up: {notes}").format(
                    notes="; ".join(result.notes) or "—"
                )
            )
        else:
            self.summary_label.setText(
                _(
                    "Round trip median {roundtrip} ms, spread {spread} ms, "
                    "T_out {t_out} ms → T_cap {t_cap} ms (kept {kept}, rejected {rejected})."
                ).format(
                    roundtrip=f"{summary.roundtrip_ms:.2f}",
                    spread=f"{summary.spread_ms:.2f}",
                    t_out=f"{summary.t_out_ms:.2f}",
                    t_cap=f"{summary.t_cap_ms:.2f}",
                    kept=len(summary.kept_ms),
                    rejected=len(summary.rejected_ms),
                )
            )
        self._update_buttons()

    def _on_failed(self, message: str) -> None:
        """Прогон не удался: показать причину, «Принять» не включать."""
        self._running = False
        self.summary_label.setText(
            _("Calibration failed: {message}").format(message=message)
        )
        self._update_buttons()

    def _fill_table(self, result: CalibrationRunResult) -> None:
        """Заполнить таблицу кликов: подача, приход, round trip."""
        self.table.setRowCount(len(result.samples))
        for row, sample in enumerate(result.samples):
            values = (
                str(row + 1),
                f"{sample.t_submit_ns / 1e6:.1f}",
                f"{sample.t_arrival_ns / 1e6:.1f}",
                f"{sample.roundtrip_ms:.2f}",
            )
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                self.table.setItem(row, column, item)

    # --- действия ------------------------------------------------------

    def _trim(self, delta_ms: int) -> None:
        """Подкрутить принимаемое значение на шаг (путь звука, не визуальный трим)."""
        if self.accepted_value is None:
            return
        self._trim_ms += delta_ms
        trimmed = self.accepted_value
        assert trimmed is not None
        self.summary_label.setText(
            _("Trim {trim:+d} ms → capture_latency_ms {value} ms.").format(
                trim=self._trim_ms, value=f"{trimmed:.2f}"
            )
        )

    def _accept_measurement(self) -> None:
        """Записать профиль в overlay и применить значение к компоненту."""
        result = self._result
        if result is None or result.summary is None or not self._target.config_path:
            return
        value = self.accepted_value
        assert value is not None
        summary = result.summary
        profile = make_profile(
            CalibrationSummary(
                roundtrip_ms=summary.roundtrip_ms,
                spread_ms=summary.spread_ms,
                t_out_ms=summary.t_out_ms,
                t_cap_ms=value,
                kept_ms=summary.kept_ms,
                rejected_ms=summary.rejected_ms,
            ),
            device_id=self._target.device_id,
            source=self._target.settings.source,
            latency_msec=self._target.settings.latency_msec,
            measured_at=datetime.now().isoformat(timespec="seconds"),
        )
        try:
            written = self._saver(overlay_path(self._target.config_path), profile)
        except OSError as error:
            logger.exception("calibration overlay write failed")
            self.summary_label.setText(
                _("The profile was not written: {error}").format(error=error)
            )
            return
        self._refresh_state()
        if self._applier is not None:
            self._applier(value)
        self.summary_label.setText(
            _(
                "Saved {value} ms to {path} (applied to the running audio stream)."
            ).format(value=f"{value:.2f}", path=written)
        )
        self._update_buttons()

    def _reset(self) -> None:
        """Удалить профиль своего устройства: вернуться к дефолту по типу."""
        if not self._target.config_path:
            return
        try:
            removed = self._remover(
                overlay_path(self._target.config_path), self._target.device_id
            )
        except OSError as error:
            logger.exception("calibration overlay reset failed")
            self.summary_label.setText(
                _("The profile was not removed: {error}").format(error=error)
            )
            return
        self._result = None
        self._trim_ms = 0
        self.table.setRowCount(0)
        self._refresh_state()
        if removed and self._applier is not None:
            self._applier(None)
        self.summary_label.setText(
            _("Calibration profile removed: the default by source type applies.")
            if removed
            else _("There is no calibration profile for this device.")
        )
        self._update_buttons()


__all__ = [
    "TRIM_STEP_MS",
    "CalibrationDialog",
    "CalibrationTarget",
    "build_target",
    "config_value_from_file",
]
