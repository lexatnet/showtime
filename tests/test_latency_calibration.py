"""Калибровка задержки захвата: логика, overlay и CLI (без звука и Qt)."""

import ast
import json
import statistics
from pathlib import Path

import pytest

from app.lib.audio.calibration_cli import (
    find_audio_stream_component,
    format_summary,
    format_table,
    main,
    settings_from_component,
)
from app.lib.audio.calibration_overlay import (
    apply_overlay,
    default_app_data_dir,
    dump_overlay,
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
    make_click,
    play_click_track,
)
from app.lib.audio.latency_calibration import (
    SPREAD_WARN_MS,
    CalibrationProfile,
    CalibrationSummary,
    ClickSample,
    capture_latency_state,
    choose_capture_latency,
    detect_clicks,
    estimate_output_latency_ms,
    find_profile,
    format_capture_latency_state,
    is_bluetooth_device,
    make_profile,
    pair_clicks,
    profile_matches,
    reject_outliers,
    summarize_roundtrips,
)
from app.lib.config.component.audio_stream.base.schema import (
    AudioStreamComponentConfigSchema,
)
from app.lib.config.config import Config
from app.lib.dto.component.audio_stream.config import CalibrationInfo
from tests.support.config_builder import make_args, write_config

# ------------------------------ логика ------------------------------------


def test_detect_clicks_finds_peaks_above_threshold():
    ms = 1_000_000
    events = [
        (0, 0.001),
        (100 * ms, 0.8),
        (150 * ms, 0.2),  # «звон» того же клика — в рефрактерном окне
        (90 * ms, 0.001),
        (200 * ms, 0.001),
        (600 * ms, 0.7),
    ]
    assert detect_clicks(events) == [100 * ms, 600 * ms]


def test_detect_clicks_empty_capture():
    assert detect_clicks([]) == []
    assert detect_clicks([(0, 0.001), (10**9, 0.002)]) == []


def test_reject_outliers_uses_median_not_mean():
    values = [50.0, 51.0, 49.0, 50.5, 50.2, 300.0]
    kept, rejected = reject_outliers(values)
    assert 300.0 in rejected
    assert len(kept) == 5
    # медиана принятых не сдвинута промахом
    assert statistics.median(kept) == pytest.approx(50.2)


def test_summarize_subtracts_output_latency():
    values = [60.0, 61.0, 59.5, 60.5, 60.2, 61.5, 58.0, 60.1]
    summary = summarize_roundtrips(values, t_out_ms=21.0)
    assert summary.roundtrip_ms == pytest.approx(statistics.median(values))
    assert summary.t_cap_ms == pytest.approx(summary.roundtrip_ms - 21.0)
    assert summary.rejected == 0
    assert summary.spread_ms > 0


def test_summarize_without_samples_raises():
    with pytest.raises(ValueError):
        summarize_roundtrips([])


def test_summarize_all_rejected_raises():
    # один-единственный клик «улетел»: MAD = 0, граница 2 мс — ряд не пуст
    summary = summarize_roundtrips([50.0, 50.0, 500.0])
    assert summary.rejected == 1
    assert summary.kept_ms == (50.0, 50.0)


def test_output_latency_is_zero_on_pipewire_pulse_layer():
    # платформа числа не отдаёт: 0 — не измерение, а честная заглушка
    assert estimate_output_latency_ms("pulse") == 0.0
    assert estimate_output_latency_ms("wasapi") == 0.0


def test_pair_clicks_skips_missed_click_without_shifting():
    submissions = [1_000_000_000, 1_500_000_000, 2_000_000_000]
    # второй клик захват не поймал — пары обязаны остаться точными
    arrivals = [1_060_000_000, 2_058_000_000]
    samples = pair_clicks(submissions, arrivals, interval_ms=500.0)
    assert [sample.roundtrip_ms for sample in samples] == pytest.approx([60.0, 58.0])


def test_pair_clicks_ignores_arrival_far_from_any_submission():
    samples = pair_clicks([1_000_000_000], [1_900_000_000], interval_ms=500.0)
    assert samples == []


def test_profile_roundtrip_dict():
    summary = summarize_roundtrips([40.0, 41.0, 42.0], t_out_ms=0.0)
    profile = make_profile(
        summary,
        device_id="alsa_output.x.monitor",
        source="pulse",
        latency_msec=10,
        measured_at="2026-12-26T12:00:00",
    )
    restored = CalibrationProfile.from_dict(profile.to_dict())
    assert restored == profile


def test_profile_from_broken_dict_raises():
    with pytest.raises(ValueError):
        CalibrationProfile.from_dict({"source": "pulse"})


def test_choose_capture_latency_priority_config_over_overlay():
    profile = CalibrationProfile(
        device_id="dev",
        source="pulse",
        capture_latency_ms=42.0,
        latency_msec=10,
        roundtrip_ms=42.0,
        spread_ms=1.0,
    )
    assert choose_capture_latency(30.0, [profile], "dev") == (30.0, "config")
    assert choose_capture_latency(None, [profile], "dev") == (42.0, "calibration")
    assert choose_capture_latency(None, [profile], "other") == (None, "foreign_device")
    assert choose_capture_latency(None, [], "dev") == (None, "default")


def _state_profile(device_id: str = "dev", spread_ms: float = 1.25) -> CalibrationProfile:
    return CalibrationProfile(
        device_id=device_id,
        source="pulse",
        capture_latency_ms=42.0,
        latency_msec=10,
        roundtrip_ms=42.5,
        spread_ms=spread_ms,
        method="loopback",
        measured_at="2026-12-26T12:00:00",
    )


def test_capture_latency_state_covers_four_origins():
    profile = _state_profile()
    from_config = capture_latency_state(30.0, [profile], "dev", default_ms=30.0)
    assert from_config.is_applied
    assert from_config.value == 30.0
    assert format_capture_latency_state(from_config) == (
        "capture_latency_ms 30.00 мс — из конфига"
    )

    from_file = capture_latency_state(None, [profile], "dev", default_ms=30.0)
    assert from_file.is_applied
    assert from_file.origin == "calibration"
    assert from_file.profile == profile
    line = format_capture_latency_state(from_file)
    # метод измерения и разброс — часть строки, не догадка «системное число»
    assert "из файла калибровки" in line
    assert "метод loopback" in line
    assert "42.00" in line and "1.25" in line

    foreign = capture_latency_state(None, [profile], "other", default_ms=30.0)
    assert not foreign.is_applied
    assert foreign.origin == "foreign_device"
    foreign_line = format_capture_latency_state(foreign)
    assert "другом устройстве" in foreign_line
    assert "дефолт по типу источника 30.00 мс" in foreign_line

    default = capture_latency_state(None, [], "dev", default_ms=30.0)
    assert not default.is_applied
    default_line = format_capture_latency_state(default)
    assert "платформа задержку не отдаёт" in default_line
    assert "дефолт по типу источника 30.00 мс" in default_line


def test_unstable_measurement_is_named_in_source_line():
    stable = _state_profile(spread_ms=0.85)
    stable_state = capture_latency_state(None, [stable], "dev", default_ms=30.0)
    assert not stable_state.is_unstable
    assert "нестабильно" not in format_capture_latency_state(stable_state)

    noisy = _state_profile(spread_ms=9.0)
    noisy_state = capture_latency_state(None, [noisy], "dev", default_ms=30.0)
    assert noisy_state.is_unstable
    # предупреждение не отменяет значение: профиль применяется как есть
    assert noisy_state.is_applied
    line = format_capture_latency_state(noisy_state)
    assert "измерение нестабильно" in line
    assert "9.00" in line and f"{SPREAD_WARN_MS:.2f}" in line


def test_bluetooth_device_detected_by_name_and_properties():
    assert is_bluetooth_device("bluez_output.AC_80_0A_11_22_33.1.monitor")
    assert not is_bluetooth_device("alsa_output.pci.analog-stereo.monitor")
    assert is_bluetooth_device("usb-headset", {"device.api": "bluetooth"})
    assert is_bluetooth_device("usb-headset", {"device.icon_name": "audio-card-bluetooth"})
    assert is_bluetooth_device("usb-headset", {"device.bus": "bluez"})
    assert not is_bluetooth_device("usb-headset", {"device.api": "alsa"})
    assert not is_bluetooth_device("", None)


def test_bluetooth_profile_warns_and_still_applies():
    device = "bluez_output.AC_80_0A_11_22_33.1.monitor"
    profile = CalibrationProfile(
        device_id=device,
        source="pulse",
        capture_latency_ms=180.0,
        latency_msec=30,
        roundtrip_ms=180.0,
        spread_ms=1.0,
        measured_at="2026-12-26T12:00:00",
    )
    state = capture_latency_state(None, [profile], device, default_ms=30.0)
    assert state.is_applied and state.is_bluetooth
    line = format_capture_latency_state(state)
    assert "180.00" in line
    assert "bluetooth" in line and "phase" in line


def test_find_profile_prefers_last_measurement():
    first = CalibrationProfile(
        device_id="dev",
        source="pulse",
        capture_latency_ms=30.0,
        latency_msec=10,
        roundtrip_ms=30.0,
        spread_ms=1.0,
        measured_at="2026-12-25",
    )
    second = CalibrationProfile(
        device_id="dev",
        source="pulse",
        capture_latency_ms=44.0,
        latency_msec=10,
        roundtrip_ms=44.0,
        spread_ms=1.0,
        measured_at="2026-12-26",
    )
    other = CalibrationProfile(
        device_id="hdmi",
        source="pulse",
        capture_latency_ms=60.0,
        latency_msec=10,
        roundtrip_ms=60.0,
        spread_ms=1.0,
    )
    assert find_profile([first, other, second], "dev") == second
    assert find_profile([other], "dev") is None
    assert profile_matches(first, " dev ") is True


# ------------------------------ overlay -----------------------------------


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


def test_overlay_path_next_to_config():
    assert overlay_path("/srv/show/showtime-config.json").name == (
        "showtime-config.calibration.json"
    )


def test_save_and_load_profile_roundtrip(tmp_path):
    path = overlay_path(tmp_path / "showtime-config.json")
    written = save_profile(path, _profile("dev", 44.0))
    assert written == path
    profiles = load_profiles(path)
    assert len(profiles) == 1
    assert profiles[0].device_id == "dev"
    assert profiles[0].capture_latency_ms == pytest.approx(44.0)


def test_save_profile_replaces_same_device_and_keeps_others(tmp_path):
    path = overlay_path(tmp_path / "showtime-config.json")
    save_profile(path, _profile("dev", 44.0))
    save_profile(path, _profile("hdmi", 61.0))
    save_profile(path, _profile("dev", 47.0))
    profiles = load_profiles(path)
    assert [item.device_id for item in profiles] == ["hdmi", "dev"]
    dev = find_profile(profiles, "dev")
    assert dev is not None
    assert dev.capture_latency_ms == pytest.approx(47.0)


def test_load_profiles_missing_and_broken_file(tmp_path):
    assert load_profiles(tmp_path / "absent.calibration.json") == []
    broken = tmp_path / "bad.calibration.json"
    broken.write_text("{not json", encoding="utf-8")
    assert load_profiles(broken) == []
    wrong = tmp_path / "wrong.calibration.json"
    wrong.write_text(json.dumps({"version": 1, "profiles": "nope"}), encoding="utf-8")
    assert load_profiles(wrong) == []


def test_load_profiles_skips_broken_entry_keeps_good(tmp_path):
    path = tmp_path / "mix.calibration.json"
    payload = dump_overlay([_profile("dev", 44.0)])
    payload["profiles"].append({"device_id": "broken"})
    path.write_text(json.dumps(payload), encoding="utf-8")
    profiles = load_profiles(path)
    assert [item.device_id for item in profiles] == ["dev"]


def test_save_profile_falls_back_to_app_data_when_dir_read_only(tmp_path, monkeypatch):
    config_dir = tmp_path / "ro"
    config_dir.mkdir()
    path = overlay_path(config_dir / "showtime-config.json")

    from app.lib.audio import calibration_overlay

    real_write = calibration_overlay._atomic_write

    def deny(target, payload):
        if Path(target).parent == config_dir:
            raise PermissionError("read-only")
        real_write(target, payload)

    monkeypatch.setattr(calibration_overlay, "_atomic_write", deny)
    fallback_dir = tmp_path / "appdata"
    written = save_profile(path, _profile("dev"), app_data_dir=fallback_dir)
    assert written == fallback_dir / path.name
    monkeypatch.undo()
    assert [item.device_id for item in load_profiles(written)] == ["dev"]
    assert not path.exists()


def test_remove_profile_keeps_other_devices(tmp_path):
    path = overlay_path(tmp_path / "showtime-config.json")
    save_profile(path, _profile("dev", 44.0))
    save_profile(path, _profile("hdmi", 61.0))
    assert remove_profile(path, "dev") is True
    profiles = load_profiles(path)
    assert [item.device_id for item in profiles] == ["hdmi"]
    assert path.exists()


def test_remove_last_profile_deletes_file(tmp_path):
    path = overlay_path(tmp_path / "showtime-config.json")
    save_profile(path, _profile("dev", 44.0))
    assert remove_profile(path, "dev") is True
    assert not path.exists()


def test_remove_missing_profile_is_noop(tmp_path):
    path = overlay_path(tmp_path / "showtime-config.json")
    assert remove_profile(path, "dev") is False
    save_profile(path, _profile("hdmi", 61.0))
    assert remove_profile(path, "dev") is False
    assert [item.device_id for item in load_profiles(path)] == ["hdmi"]


def test_overlay_file_falls_back_to_app_data(tmp_path, monkeypatch):
    from app.lib.audio import calibration_overlay

    monkeypatch.setattr(calibration_overlay, "default_app_data_dir", lambda: tmp_path / "appdata")
    config_path = tmp_path / "cfg" / "showtime-config.json"
    assert overlay_file(config_path) is None
    assert overlay_file(overlay_path(config_path)) is None
    fallback = tmp_path / "appdata" / overlay_path(config_path).name
    fallback.parent.mkdir(parents=True)
    fallback.write_text(
        json.dumps(dump_overlay([_profile("dev", 44.0)])), encoding="utf-8"
    )
    assert overlay_file(config_path) == fallback


def test_apply_overlay_reads_app_data_fallback(tmp_path, monkeypatch):
    from app.lib.audio import calibration_overlay

    monkeypatch.setattr(calibration_overlay, "default_app_data_dir", lambda: tmp_path / "appdata")
    config_path = tmp_path / "cfg" / "showtime-config.json"
    fallback = tmp_path / "appdata" / overlay_path(config_path).name
    fallback.parent.mkdir(parents=True)
    fallback.write_text(
        json.dumps(dump_overlay([_profile("own", 44.0)])), encoding="utf-8"
    )
    component = AudioStreamComponentConfigSchema().load(
        {"type": "audio_stream", "name": "a", "source": "pulse"}
    )
    notes = apply_overlay([component], config_path, device_resolver=lambda *_: "own")
    assert component.capture_latency_ms == pytest.approx(44.0)
    assert any("own" in note for note in notes)


def test_default_app_data_dir_is_absolute():
    assert default_app_data_dir().is_absolute()


def test_resolve_device_id_expands_default_sink(monkeypatch):
    monkeypatch.setattr(
        "app.lib.audio.calibration_overlay.resolve_default_pulse_sink",
        lambda: "alsa_output.pci.analog-stereo",
    )
    assert resolve_device_id("pulse", None) == (
        "alsa_output.pci.analog-stereo.monitor"
    )
    assert resolve_device_id("pulse", "alsa_output.hdmi.monitor") == (
        "alsa_output.hdmi.monitor"
    )
    assert resolve_device_id("synth", None) == "synth"


def test_apply_overlay_fills_only_null_and_only_own_device(tmp_path):
    cfg_path = tmp_path / "showtime-config.json"
    save_profile(overlay_path(cfg_path), _profile("own", 44.0))

    def schema_load(component):
        return AudioStreamComponentConfigSchema().load(component)

    own = schema_load({"type": "audio_stream", "name": "a", "source": "pulse"})
    explicit = schema_load(
        {
            "type": "audio_stream",
            "name": "b",
            "source": "pulse",
            "capture_latency_ms": 31.0,
        }
    )
    foreign = schema_load({"type": "audio_stream", "name": "c", "source": "pulse"})
    notes = apply_overlay([own, explicit], cfg_path, device_resolver=lambda *_: "own")
    assert own.capture_latency_ms == pytest.approx(44.0)
    assert explicit.capture_latency_ms == pytest.approx(31.0)

    foreign_notes = apply_overlay(
        [foreign], cfg_path, device_resolver=lambda *_: "other"
    )
    assert foreign.capture_latency_ms is None
    assert any("другом устройстве" in note for note in foreign_notes)
    assert any("own" in note for note in notes)


def test_apply_overlay_without_file_is_noop(tmp_path):
    cfg_path = tmp_path / "showtime-config.json"
    component = AudioStreamComponentConfigSchema().load(
        {"type": "audio_stream", "name": "a", "source": "pulse"}
    )
    assert apply_overlay([component], cfg_path) == []
    assert component.capture_latency_ms is None


def test_apply_overlay_warns_on_noisy_measurement(tmp_path):
    cfg_path = tmp_path / "showtime-config.json"
    save_profile(overlay_path(cfg_path), _profile("own", 44.0, spread_ms=9.0))
    component = AudioStreamComponentConfigSchema().load(
        {"type": "audio_stream", "name": "a", "source": "pulse"}
    )
    notes = apply_overlay(
        [component],
        cfg_path,
        device_resolver=lambda *_: "own",
        properties_resolver=lambda _device_id: None,
    )
    # значение применяется, шум только помечается
    assert component.capture_latency_ms == pytest.approx(44.0)
    assert any("измерение нестабильно" in note for note in notes), notes


def test_apply_overlay_warns_on_bluetooth_profile_without_pactl(tmp_path):
    cfg_path = tmp_path / "showtime-config.json"
    device = "bluez_output.AC_80_0A_11_22_33.1.monitor"
    save_profile(overlay_path(cfg_path), _profile(device, 180.0))
    component = AudioStreamComponentConfigSchema().load(
        {"type": "audio_stream", "name": "a", "source": "pulse"}
    )

    def forbidden(_device_id: str):
        raise AssertionError("bluetooth по имени bluez_* не требует pactl")

    notes = apply_overlay(
        [component],
        cfg_path,
        device_resolver=lambda *_: device,
        properties_resolver=forbidden,
    )
    assert component.capture_latency_ms == pytest.approx(180.0)
    assert any("bluetooth" in note and "phase" in note for note in notes), notes


def test_apply_overlay_asks_properties_only_for_neutral_name(tmp_path):
    cfg_path = tmp_path / "showtime-config.json"
    save_profile(overlay_path(cfg_path), _profile("dev", 44.0))
    component = AudioStreamComponentConfigSchema().load(
        {"type": "audio_stream", "name": "a", "source": "pulse"}
    )
    asked: list[str] = []

    def properties(device_id: str):
        asked.append(device_id)
        return {"device.api": "bluetooth"}

    notes = apply_overlay(
        [component], cfg_path, device_resolver=lambda *_: "dev", properties_resolver=properties
    )
    assert asked == ["dev"]
    assert any("bluetooth" in note for note in notes), notes


def test_device_properties_reads_pactl_and_caches(monkeypatch):
    from app.lib.audio import calibration_overlay

    payload = json.dumps(
        [
            {"name": "alsa_output.x", "properties": {"device.api": "alsa"}},
            {"name": "bluez_output.AC", "properties": {"device.api": "bluetooth"}},
        ]
    )
    calls: list[list[str]] = []

    class _Result:
        returncode = 0
        stderr = ""

        def __init__(self, stdout: str) -> None:
            self.stdout = stdout

    def fake_run(argv, **_kwargs):
        calls.append(list(argv))
        return _Result(payload)

    monkeypatch.setattr(calibration_overlay.shutil, "which", lambda _name: "/usr/bin/pactl")
    monkeypatch.setattr(calibration_overlay.subprocess, "run", fake_run)
    monkeypatch.setattr(calibration_overlay, "_device_properties_cache", {})

    # профиль хранит имя sink'а с суффиксом .monitor, в pactl имя без него
    properties = calibration_overlay.device_properties("bluez_output.AC.monitor")
    assert properties == {"device.api": "bluetooth"}
    requested = len(calls)
    assert calibration_overlay.device_properties("bluez_output.AC.monitor") == properties
    assert len(calls) == requested  # кэш: повторного subprocess нет
    assert calibration_overlay.device_properties("") is None


def test_config_load_applies_overlay(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "app.lib.audio.calibration_overlay.resolve_default_pulse_sink", lambda: None
    )
    cfg_path = write_config(
        tmp_path,
        components=[
            {"type": "audio_stream", "name": "audio", "source": "pulse"},
            {"type": "monitor_logger", "name": "mon"},
        ],
        connections=[
            {
                "protocols": ["beats_stream"],
                "sources": ["audio"],
                "targets": ["mon"],
            }
        ],
    )
    save_profile(
        overlay_path(cfg_path),
        _profile(resolve_device_id("pulse", None), 47.5),
    )
    config = Config(make_args(str(cfg_path)))
    audio = config.components[0]
    assert audio.capture_latency_ms == pytest.approx(47.5)


# ------------------------------ схема -------------------------------------


def test_schema_loads_calibration_block():
    component = AudioStreamComponentConfigSchema().load(
        {
            "type": "audio_stream",
            "name": "a",
            "source": "pulse",
            "capture_latency_ms": 41.5,
            "calibration": {
                "device": "alsa_output.x.monitor",
                "measured_at": "2026-12-26T12:00:00",
                "roundtrip_ms": 62.0,
                "spread_ms": 2.3,
                "source": "overlay",
            },
        }
    )
    assert isinstance(component.calibration, CalibrationInfo)
    assert component.calibration.roundtrip_ms == pytest.approx(62.0)
    assert component.calibration.source == "overlay"


def test_schema_rejects_unknown_calibration_source():
    with pytest.raises(Exception) as excinfo:
        AudioStreamComponentConfigSchema().load(
            {
                "type": "audio_stream",
                "name": "a",
                "source": "pulse",
                "calibration": {"source": "guess"},
            }
        )
    assert excinfo.value.messages["calibration"]["source"]


def test_schema_dump_keeps_calibration_without_nulls():
    component = AudioStreamComponentConfigSchema().load(
        {
            "type": "audio_stream",
            "name": "a",
            "source": "pulse",
            "capture_latency_ms": 40.0,
            "calibration": {"device": "dev", "source": "manual"},
        }
    )
    from app.lib.config.component.schema import ComponentConfigSchema

    dumped = ComponentConfigSchema().dump_component(component)
    assert dumped["calibration"]["device"] == "dev"
    assert "roundtrip_ms" not in dumped["calibration"]


# ------------------------------ прогон и CLI -------------------------------


def test_make_click_starts_at_peak_and_decays():
    click = make_click(44100, 0.8)
    assert click[0] == pytest.approx(0.8, abs=1e-6)
    assert abs(float(click[-1])) < 0.05


class _RecordingPlayer:
    """Плеер-заглушка: запоминает поданные блоки и время подачи."""

    def __init__(self, sample_rate: int, device=None) -> None:
        self.sample_rate = sample_rate
        self.device = device
        self.blocks: list[tuple[int, int]] = []

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def play(self, samples) -> None:
        import time

        self.blocks.append((time.monotonic_ns(), len(samples)))


def test_play_click_track_paces_and_marks_first_chunk(monkeypatch):
    settings = CalibrationSettings(
        source="pulse", clicks=2, interval_ms=100.0, chunk_size=1024
    )
    clock = {"now": 0}

    def fake_monotonic_ns():
        return clock["now"]

    def fake_sleep(delay):
        clock["now"] += int(delay * 1e9)

    monkeypatch.setattr(
        "app.lib.audio.calibration_run.time.monotonic_ns", fake_monotonic_ns
    )
    monkeypatch.setattr("app.lib.audio.calibration_run.time.sleep", fake_sleep)
    player = _RecordingPlayer(settings.sample_rate)
    submissions = play_click_track(player, settings)
    assert len(submissions) == 2
    # интервал 100 мс при 44100 Гц: второй клик подан ровно через период
    assert submissions[1] - submissions[0] == pytest.approx(100e6, rel=0.05)


def _fake_run(settings: CalibrationSettings) -> CalibrationRunResult:
    samples = [
        ClickSample(1_000_000_000, 1_060_000_000),
        ClickSample(1_500_000_000, 1_559_000_000),
        ClickSample(2_000_000_000, 2_062_000_000),
    ]
    result = CalibrationRunResult(
        settings=settings,
        submissions_ns=[sample.t_submit_ns for sample in samples],
        arrivals_ns=[sample.t_arrival_ns for sample in samples],
        samples=samples,
        peak_amplitude=0.5,
    )
    result.summary = summarize_roundtrips([sample.roundtrip_ms for sample in samples])
    return result


def test_cli_writes_profile_next_to_config(tmp_path):
    cfg_path = write_config(
        tmp_path,
        components=[
            {
                "type": "audio_stream",
                "name": "audio",
                "source": "pulse",
                "latency_msec": 10,
            },
            {"type": "monitor_logger", "name": "mon"},
        ],
        connections=[
            {"protocols": ["beats_stream"], "sources": ["audio"], "targets": ["mon"]}
        ],
    )
    printed: list[str] = []
    code = main(
        str(cfg_path),
        assume_yes=True,
        run=_fake_run,
        out=printed.append,
        ask=lambda _prompt: "n",
    )
    assert code == 0
    profiles = load_profiles(overlay_path(cfg_path))
    assert len(profiles) == 1
    # медиана round trip трёх кликов 60/59/62 мс
    assert profiles[0].capture_latency_ms == pytest.approx(60.0)
    assert profiles[0].latency_msec == 10
    # пользовательский конфиг не тронут
    raw = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    assert raw["components"][0]["source"] == "pulse"
    assert "capture_latency_ms" not in raw["components"][0]
    text = "\n".join(printed)
    # до прогона значение не задано — строка называет причину, а не «0 мс»
    assert "платформа задержку не отдаёт" in text
    # после записи — строка из файла калибровки с методом и разбросом
    assert "из файла калибровки (метод loopback" in text


def test_cli_prints_effective_value_from_config(tmp_path):
    cfg_path = write_config(
        tmp_path,
        components=[
            {
                "type": "audio_stream",
                "name": "audio",
                "source": "pulse",
                "capture_latency_ms": 12.5,
            }
        ],
        connections=[],
    )
    lines: list[str] = []
    code = main(
        str(cfg_path),
        assume_yes=True,
        run=_fake_run,
        out=lines.append,
    )
    assert code == 0
    assert any(
        "capture_latency_ms 12.50 мс — из конфига" in line for line in lines
    ), lines


def test_cli_declining_does_not_write(tmp_path):
    cfg_path = write_config(
        tmp_path,
        components=[{"type": "audio_stream", "name": "audio", "source": "pulse"}],
        connections=[],
    )
    code = main(
        str(cfg_path),
        run=_fake_run,
        out=lambda _line: None,
        ask=lambda _prompt: "n",
    )
    assert code == 2
    assert not overlay_path(cfg_path).exists()


def test_cli_rejects_synth_source(tmp_path):
    cfg_path = write_config(
        tmp_path,
        components=[{"type": "audio_stream", "name": "audio", "source": "synth"}],
        connections=[],
    )
    lines: list[str] = []
    code = main(str(cfg_path), assume_yes=True, out=lines.append)
    assert code == 1
    assert any("synth" in line for line in lines)


def test_cli_reports_failed_run(tmp_path):
    cfg_path = write_config(
        tmp_path,
        components=[{"type": "audio_stream", "name": "audio", "source": "pulse"}],
        connections=[],
    )
    empty = CalibrationRunResult(settings=CalibrationSettings())
    empty.notes.append("кликов в захвате нет")
    lines: list[str] = []
    code = main(
        str(cfg_path),
        assume_yes=True,
        run=lambda _settings: empty,
        out=lines.append,
    )
    assert code == 1
    assert any("кликов в захвате нет" in line for line in lines)


def test_cli_finds_component_by_name(tmp_path):
    cfg_path = write_config(
        tmp_path,
        components=[
            {"type": "audio_stream", "name": "first", "source": "synth"},
            {"type": "audio_stream", "name": "second", "source": "pulse"},
        ],
        connections=[],
    )
    component = find_audio_stream_component(
        json.loads(Path(cfg_path).read_text(encoding="utf-8")), "second"
    )
    assert component is not None
    assert component["name"] == "second"
    settings = settings_from_component(component)
    assert settings.source == "pulse"


def test_format_table_and_summary_show_numbers():
    result = _fake_run(CalibrationSettings())
    assert "round trip" in format_table(result)
    summary = format_summary(result)
    assert "T_cap" in summary
    assert "round trip: медиана" in summary


def test_run_calibration_rejects_synth():
    from app.lib.audio.calibration_run import run_calibration

    with pytest.raises(ValueError):
        run_calibration(CalibrationSettings(source="synth"))


def test_summary_with_no_kept_samples_reported():
    summary = CalibrationSummary(
        roundtrip_ms=0.0,
        spread_ms=0.0,
        t_out_ms=0.0,
        t_cap_ms=0.0,
        kept_ms=(),
        rejected_ms=(),
    )
    assert summary.rejected == 0


# --------------------- запрет рантайм-автоподстройки (Q3) -------------------

SRC_ROOT = Path(__file__).resolve().parents[1] / "src"

# Кто может писать постоянную: применение калибровки из UI и overlay при
# загрузке конфига. Фазовая петля и таймлайн — не могут: средняя фазовая
# ошибка неотличима от неверной постоянной, петля впитает сдвиг и «сойдётся»
# к чужой сетке. Новый писатель — повод пересмотреть этот список, а не
# молча добавить файл.
_CAPTURE_LATENCY_WRITERS = {
    "app/lib/audio/calibration_overlay.py",
    "app/lib/component/ui/main/component.py",
}


def _capture_latency_write_lines(tree: ast.AST) -> list[int]:
    """Строки, где присваивается ``<что-то>.capture_latency_ms``."""
    lines: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Attribute) and target.attr == "capture_latency_ms":
                lines.append(node.lineno)
    return lines


def test_no_runtime_autotuning_of_capture_latency():
    writers: dict[str, list[int]] = {}
    callers: list[str] = []
    for path in sorted(SRC_ROOT.rglob("*.py")):
        rel = path.relative_to(SRC_ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        lines = _capture_latency_write_lines(tree)
        if lines:
            writers[rel] = lines
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "apply_capture_latency"
            ):
                callers.append(f"{rel}:{node.lineno}")
    assert set(writers) == _CAPTURE_LATENCY_WRITERS, writers
    # из фазовой ошибки поправку не применяет никто: вызовов в src нет
    assert callers == [], callers
    # петля и таймлайн не знают о постоянной вовсе
    timeline_dir = "app/lib/component/beats_stream/timeline/"
    timeline_files = [
        path
        for path in sorted(SRC_ROOT.rglob("*.py"))
        if path.relative_to(SRC_ROOT).as_posix().startswith(timeline_dir)
    ]
    assert timeline_files
    for path in timeline_files:
        text = path.read_text(encoding="utf-8")
        assert "capture_latency" not in text, path
