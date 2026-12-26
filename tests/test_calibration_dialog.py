"""Диалог калибровки захвата (этап 6b): состояние, приём, сброс — без звука.

Прогон подменён детерминированной функцией, overlay пишется в ``tmp_path``:
звуковая карта, ``pactl`` и реальный ``audio_stream`` не нужны.
"""

import json
import time

import pytest

from app.lib.audio.calibration_overlay import load_profiles, overlay_path, save_profile
from app.lib.audio.calibration_run import CalibrationRunResult, CalibrationSettings
from app.lib.audio.latency_calibration import (
    CalibrationProfile,
    ClickSample,
    summarize_roundtrips,
)
from app.lib.component.ui.main.calibration_dialog import (
    TRIM_STEP_MS,
    CalibrationDialog,
    CalibrationTarget,
    build_target,
    config_value_from_file,
)
from app.lib.component.ui.main.shortcut_engine import ShortcutEngine
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.dto.component.component_type import ComponentType

ROUNDTRIPS_MS = (19.8, 20.4, 19.5, 20.1, 45.0, 19.9, 20.2, 20.0)


@pytest.fixture(autouse=True)
def no_pactl(monkeypatch):
    """Диалог не ходит в ``pactl`` в тестах: свойства устройства подменяются."""
    monkeypatch.setattr(
        "app.lib.component.ui.main.calibration_dialog.device_properties",
        lambda _device_id: None,
    )


def _profile(device_id: str, value: float = 44.0, spread_ms: float = 1.5) -> CalibrationProfile:
    return CalibrationProfile(
        device_id=device_id,
        source="pulse",
        capture_latency_ms=value,
        latency_msec=10,
        roundtrip_ms=value,
        spread_ms=spread_ms,
        measured_at="2026-12-26T12:00:00",
    )


def fake_runner(settings) -> CalibrationRunResult:
    """Детерминированный «прогон»: один выброс, остальные — медиана 20 мс."""
    result = CalibrationRunResult(settings=settings)
    result.submissions_ns = [index * 500_000_000 for index in range(len(ROUNDTRIPS_MS))]
    result.arrivals_ns = [
        submit + int(round(roundtrip * 1e6))
        for submit, roundtrip in zip(result.submissions_ns, ROUNDTRIPS_MS)
    ]
    result.samples = [
        ClickSample(t_submit_ns=submit, t_arrival_ns=arrival)
        for submit, arrival in zip(result.submissions_ns, result.arrivals_ns)
    ]
    result.summary = summarize_roundtrips(
        [sample.roundtrip_ms for sample in result.samples]
    )
    result.peak_amplitude = 0.85
    return result


@pytest.fixture()
def config_path(tmp_path):
    path = tmp_path / "showtime-config.json"
    path.write_text(
        json.dumps(
            {
                "components": [
                    {
                        "type": "audio_stream",
                        "name": "audio",
                        "source": "pulse",
                        "latency_msec": 10,
                        "capture_latency_ms": None,
                    }
                ],
                "connections": [],
            }
        ),
        encoding="utf-8",
    )
    return path


def make_target(config_path, *, device_id="dev.monitor", source="pulse") -> CalibrationTarget:
    return CalibrationTarget(
        component_name="audio",
        settings=CalibrationSettings(source=source, latency_msec=10),
        device_id=device_id,
        config_value=config_value_from_file(str(config_path), "audio"),
        default_ms=30.0,
        config_path=str(config_path),
    )


def cell(dialog: CalibrationDialog, row: int, column: int) -> str:
    item = dialog.table.item(row, column)
    assert item is not None
    return item.text()


def wait_measured(dialog: CalibrationDialog, qapp, seconds: float = 5.0) -> None:
    deadline = time.monotonic() + seconds
    while dialog.run_result is None and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)


def test_state_default_when_no_overlay(qapp, config_path):
    dialog = CalibrationDialog(make_target(config_path), runner=fake_runner)
    assert dialog.origin == "default"
    assert "30.00" in dialog.state_label.text()
    assert not dialog.warning_label.text()
    assert dialog.apply_button.isEnabled() is False


def test_state_from_calibration_file(qapp, config_path):
    save_profile(overlay_path(config_path), _profile("dev.monitor", 44.0))
    dialog = CalibrationDialog(make_target(config_path), runner=fake_runner)
    assert dialog.origin == "calibration"
    assert "44.00" in dialog.state_label.text()
    assert "2026-12-26T12:00:00" in dialog.state_label.text()
    # метод измерения назван: лупбэк не выдаётся за системное число
    assert "loopback" in dialog.state_label.text()


def test_unstable_measurement_warns_but_value_applies(qapp, config_path):
    save_profile(overlay_path(config_path), _profile("dev.monitor", 44.0, spread_ms=0.85))
    stable = CalibrationDialog(make_target(config_path), runner=fake_runner)
    assert stable.origin == "calibration"
    assert "unstable" not in stable.warning_label.text().lower()
    assert "44.00" in stable.state_label.text()

    save_profile(overlay_path(config_path), _profile("dev.monitor", 44.0, spread_ms=9.0))
    noisy = CalibrationDialog(make_target(config_path), runner=fake_runner)
    assert "unstable" in noisy.warning_label.text().lower()
    assert "9.00" in noisy.warning_label.text()
    # значение остаётся рабочим: предупреждение не отменяет калибровку
    assert noisy.origin == "calibration"
    assert "44.00" in noisy.state_label.text()


def test_bluetooth_profile_warns_and_value_applies(qapp, config_path):
    device = "bluez_output.AC_80_0A_11_22_33.1.monitor"
    save_profile(overlay_path(config_path), _profile(device, 180.0))
    dialog = CalibrationDialog(make_target(config_path, device_id=device), runner=fake_runner)
    assert dialog.origin == "calibration"
    assert "180.00" in dialog.state_label.text()
    assert "bluetooth" in dialog.warning_label.text().lower()


def test_neutral_device_name_uses_pactl_properties(qapp, config_path):
    save_profile(overlay_path(config_path), _profile("dev.monitor", 44.0))
    dialog = CalibrationDialog(
        make_target(config_path),
        runner=fake_runner,
        properties_loader=lambda _device_id: {"device.api": "bluetooth"},
    )
    assert dialog.origin == "calibration"
    assert "bluetooth" in dialog.warning_label.text().lower()


def test_state_foreign_device_warns(qapp, config_path):
    save_profile(overlay_path(config_path), _profile("hdmi.monitor", 61.0))
    dialog = CalibrationDialog(make_target(config_path), runner=fake_runner)
    assert dialog.origin == "foreign_device"
    assert "hdmi.monitor" in dialog.warning_label.text()
    assert dialog.warning_label.isVisible() is False  # диалог не показан — текст есть


def test_state_config_wins_and_warns(qapp, tmp_path):
    path = tmp_path / "showtime-config.json"
    path.write_text(
        json.dumps(
            {
                "components": [
                    {"type": "audio_stream", "name": "audio", "source": "pulse",
                     "capture_latency_ms": 12.5}
                ],
                "connections": [],
            }
        ),
        encoding="utf-8",
    )
    target = build_target(
        AudioStreamComponentConfig(
            name="audio", type=ComponentType.AUDIO_STREAM, source="pulse"
        ),
        str(path),
        default_ms=30.0,
    )
    assert target.config_value == pytest.approx(12.5)
    dialog = CalibrationDialog(target, runner=fake_runner)
    assert dialog.origin == "config"
    assert "12.50" in dialog.state_label.text()
    assert "capture_latency_ms" in dialog.warning_label.text()


def test_measure_fills_table_and_enables_apply(qapp, config_path):
    dialog = CalibrationDialog(make_target(config_path), runner=fake_runner)
    dialog._measure()
    wait_measured(dialog, qapp)
    assert dialog.run_result is not None
    assert dialog.table.rowCount() == len(ROUNDTRIPS_MS)
    assert cell(dialog, 0, 3) == "19.80"
    assert dialog.accepted_value == pytest.approx(20.0)
    assert dialog.apply_button.isEnabled()


def test_apply_writes_overlay_applies_live_and_keeps_config(qapp, config_path):
    applied: list[float | None] = []
    dialog = CalibrationDialog(
        make_target(config_path), runner=fake_runner, applier=applied.append
    )
    dialog._measure()
    wait_measured(dialog, qapp)
    dialog._accept_measurement()

    profiles = load_profiles(overlay_path(config_path))
    assert [(item.device_id, item.capture_latency_ms) for item in profiles] == [
        ("dev.monitor", pytest.approx(20.0))
    ]
    assert profiles[0].latency_msec == 10
    assert profiles[0].method == "loopback"
    assert applied == [pytest.approx(20.0)]
    assert dialog.origin == "calibration"
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    assert raw["components"][0]["capture_latency_ms"] is None


def test_trim_shifts_accepted_value(qapp, config_path):
    dialog = CalibrationDialog(make_target(config_path), runner=fake_runner)
    dialog._measure()
    wait_measured(dialog, qapp)
    dialog._trim(TRIM_STEP_MS)
    dialog._trim(TRIM_STEP_MS)
    assert dialog.accepted_value == pytest.approx(30.0)
    dialog._accept_measurement()
    profiles = load_profiles(overlay_path(config_path))
    assert profiles[0].capture_latency_ms == pytest.approx(30.0)
    assert profiles[0].roundtrip_ms == pytest.approx(20.0)  # итог замера не подкручен


def test_reset_removes_profile_and_applies_default(qapp, config_path):
    save_profile(overlay_path(config_path), _profile("dev.monitor", 44.0))
    applied: list[float | None] = []
    dialog = CalibrationDialog(
        make_target(config_path), runner=fake_runner, applier=applied.append
    )
    dialog._reset()
    assert not overlay_path(config_path).exists()
    assert applied == [None]
    assert dialog.origin == "default"


def test_reset_keeps_other_device_profiles(qapp, config_path):
    save_profile(overlay_path(config_path), _profile("dev.monitor", 44.0))
    save_profile(overlay_path(config_path), _profile("hdmi.monitor", 61.0))
    dialog = CalibrationDialog(make_target(config_path), runner=fake_runner)
    dialog._reset()
    assert [item.device_id for item in load_profiles(overlay_path(config_path))] == [
        "hdmi.monitor"
    ]


def test_no_config_path_blocks_apply_and_reset(qapp):
    target = CalibrationTarget(
        component_name="audio",
        settings=CalibrationSettings(source="pulse", latency_msec=10),
        device_id="dev.monitor",
        config_value=None,
        default_ms=30.0,
        config_path=None,
    )
    dialog = CalibrationDialog(target, runner=fake_runner)
    dialog._measure()
    wait_measured(dialog, qapp)
    assert dialog.apply_button.isEnabled() is False
    assert dialog.reset_button.isEnabled() is False
    assert dialog.warning_label.text()


def test_synth_source_cannot_measure(qapp, config_path):
    dialog = CalibrationDialog(make_target(config_path, source="synth"), runner=fake_runner)
    assert dialog.measure_button.isEnabled() is False


def test_failed_run_reports_error_and_does_not_enable_apply(qapp, config_path):
    def broken_runner(_settings):
        raise RuntimeError("monitor is silent")

    dialog = CalibrationDialog(make_target(config_path), runner=broken_runner)
    dialog._measure()
    deadline = time.monotonic() + 5.0
    while "Calibration failed" not in dialog.summary_label.text() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert "monitor is silent" in dialog.summary_label.text()
    assert dialog.apply_button.isEnabled() is False


def test_measurement_without_pairs_keeps_apply_disabled(qapp, config_path):
    def empty_runner(settings):
        result = CalibrationRunResult(settings=settings)
        result.notes.append("no clicks found")
        return result

    dialog = CalibrationDialog(make_target(config_path), runner=empty_runner)
    dialog._measure()
    wait_measured(dialog, qapp)
    assert "no clicks found" in dialog.summary_label.text()
    assert dialog.apply_button.isEnabled() is False


def test_config_value_from_file_ignores_non_numbers(config_path):
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    raw["components"][0]["capture_latency_ms"] = "34"
    config_path.write_text(json.dumps(raw), encoding="utf-8")
    assert config_value_from_file(str(config_path), "audio") is None
    assert config_value_from_file(str(config_path), "absent") is None
    assert config_value_from_file(None) is None


def test_shortcut_action_and_window_method_exist():
    assert "show_calibration_dialog" in ShortcutEngine.ALLOWED_ACTIONS
    from app.lib.component.ui.main.main_window import MainWindow

    assert hasattr(MainWindow, "show_calibration_dialog")


def test_ui_component_provides_target_and_applies_live(tmp_path, qapp):
    """Сквозная связка: UI-компонент собирает цель и меняет живой audio_stream."""
    pytest.importorskip("aubio")
    from app.lib.config.config import Config
    from app.lib.host import Host
    from tests.support.config_builder import make_args, write_config

    cfg_path = write_config(
        tmp_path,
        [
            {
                "type": "audio_stream",
                "name": "audio",
                "source": "pulse",
                "device": "alsa_output.hdmi.monitor",
                "latency_msec": 10,
            },
            {"type": "ui_main", "name": "ui"},
        ],
        [],
    )
    host = Host(config=Config(make_args(cfg_path)), app=qapp)
    ui_component = host.components.get_by_name("ui")
    audio = host.components.get_by_name("audio")

    target = ui_component.calibration_target()
    assert target is not None
    assert target.component_name == "audio"
    assert target.device_id == "alsa_output.hdmi.monitor"
    assert target.config_path == cfg_path
    assert target.settings.latency_msec == 10
    assert target.default_ms == pytest.approx(30.0)
    assert target.config_value is None

    ui_component.apply_capture_latency(25.0)
    assert audio.capture_latency_ms == pytest.approx(25.0)
    ui_component.apply_capture_latency(None)
    assert audio.capture_latency_ms == pytest.approx(30.0)


def test_table_headers(qapp, config_path):
    dialog = CalibrationDialog(make_target(config_path), runner=fake_runner)
    assert dialog.table.columnCount() == 4
    assert [dialog.table.horizontalHeaderItem(i).text() for i in range(4)] == [
        "#",
        "Submitted, ms",
        "Arrival, ms",
        "Round trip, ms",
    ]
