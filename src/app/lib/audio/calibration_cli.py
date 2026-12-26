"""CLI-калибровка задержки захвата: прогон, таблица, запись профиля.

Действие без диалога (``--calibrate``): берёт `audio_stream` из конфига,
играет клики в текущий выход, ловит их монитором тем же путём, что в бою, и
по подтверждению пишет профиль в overlay-файл рядом с конфигом. Сам
пользовательский конфиг не трогается.
"""

import json
import logging
from datetime import datetime

from .calibration_overlay import (
    device_properties,
    load_profiles,
    overlay_file,
    overlay_path,
    resolve_device_id,
    save_profile,
)
from .calibration_run import CalibrationRunResult, CalibrationSettings, run_calibration
from .latency_calibration import (
    capture_latency_state,
    format_capture_latency_state,
    is_bluetooth_device,
    make_profile,
)

logger = logging.getLogger(__name__)


def find_audio_stream_component(data: dict, name: str | None = None) -> dict | None:
    """Найти компонент audio_stream в сыром конфиге (по имени или первый)."""
    components = data.get("components") or []
    for component in components:
        if not isinstance(component, dict):
            continue
        if component.get("type") != "audio_stream":
            continue
        if name is not None and component.get("name") != name:
            continue
        return component
    return None


def settings_from_component(component: dict) -> CalibrationSettings:
    """Настройки прогона из компонента: тот же источник и режим буфера."""
    return CalibrationSettings(
        source=str(component.get("source", "pulse")),
        device=component.get("device"),
        sample_rate=int(component.get("sample_rate", 44100)),
        latency_msec=int(component.get("latency_msec", 30)),
    )


def format_table(result: CalibrationRunResult) -> str:
    """Таблица «клик / подача / приход / round trip» для отчёта."""
    lines = ["   #    подача, мс    приход, мс   round trip, мс"]
    for index, sample in enumerate(result.samples, start=1):
        lines.append(
            f"{index:4d} {sample.t_submit_ns / 1e6:13.1f} "
            f"{sample.t_arrival_ns / 1e6:13.1f} {sample.roundtrip_ms:15.2f}"
        )
    return "\n".join(lines)


def format_summary(result: CalibrationRunResult) -> str:
    """Итог: медиана round trip, σ, T_out, итоговая T_cap и отбракованные."""
    summary = result.summary
    if summary is None:
        return "\n".join(result.notes) or "измерение не сложилось"
    rejected = ", ".join(f"{value:.2f}" for value in summary.rejected_ms) or "нет"
    lines = [
        f"кликов подано {len(result.submissions_ns)}, найдено "
        f"{len(result.arrivals_ns)}, в пары {len(result.samples)}",
        f"round trip: медиана {summary.roundtrip_ms:.2f} мс, "
        f"σ {summary.spread_ms:.2f} мс, принято {len(summary.kept_ms)}, "
        f"выбросы: {rejected}",
        f"T_out (оценка платформы): {summary.t_out_ms:.2f} мс",
        f"T_cap = round trip − T_out: {summary.t_cap_ms:.2f} мс",
        f"пик захвата: {result.peak_amplitude:.3f}",
    ]
    lines.extend(result.notes)
    return "\n".join(lines)


def main(
    config_path: str,
    component_name: str | None = None,
    assume_yes: bool = False,
    run=run_calibration,
    ask=input,
    out=print,
) -> int:
    """Прогон калибровки по конфигу и (по подтверждению) запись overlay.

    Args:
        config_path: путь к конфигу showtime.
        component_name: имя audio_stream (None — первый в конфиге).
        assume_yes: писать профиль без вопроса (для проб и скриптов).
        run: функция прогона (подмена в тестах).
        ask: функция подтверждения (подмена в тестах).
        out: вывод (подмена в тестах).

    Returns:
        Код возврата процесса: 0 — профиль записан, 1 — прогон не удался,
        2 — пользователь отказался.
    """
    try:
        with open(config_path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError) as error:
        out(f"конфиг не читается: {error}")
        return 1
    component = find_audio_stream_component(data, component_name)
    if component is None:
        out("в конфиге нет компонента audio_stream — калибровать нечего")
        return 1
    settings = settings_from_component(component)
    if settings.source == "synth":
        out(
            "источник synth: калибровать нечего (путь звука нулевой); "
            "выставьте source: pulse/wasapi и повторите"
        )
        return 1
    device_id = resolve_device_id(settings.source, settings.device)
    out(
        f"калибровка {component.get('name')}: источник {settings.source}, "
        f"устройство {device_id}, кликов {settings.clicks} через "
        f"{settings.interval_ms:.0f} мс, latency_msec {settings.latency_msec}"
    )
    # эффективное значение и источник — те же данные, что видит UI и лог
    # загрузки конфига (CaptureLatencyState), чтобы «из конфига» и «из файла
    # калибровки» не расходились между поверхностями
    overlay = overlay_file(config_path)
    profiles = load_profiles(overlay) if overlay is not None else []
    # bluetooth по имени bluez_* виден без subprocess: свойства pactl
    # спрашиваем только для нейтральных имён
    properties = (
        None if is_bluetooth_device(device_id) else device_properties(device_id)
    )
    state = capture_latency_state(
        component.get("capture_latency_ms"),
        profiles,
        device_id,
        device_properties=properties,
    )
    out(format_capture_latency_state(state))
    out("клики уйдут в текущий выход — убедитесь, что играет тишина/пауза")
    try:
        result = run(settings)
    except (OSError, RuntimeError, ValueError) as error:
        out(f"прогон не удался: {error}")
        return 1
    out(format_table(result))
    out(format_summary(result))
    if result.summary is None:
        return 1
    profile = make_profile(
        result.summary,
        device_id=device_id,
        source=settings.source,
        latency_msec=settings.latency_msec,
        measured_at=datetime.now().isoformat(timespec="seconds"),
    )
    target = overlay_path(config_path)
    if not assume_yes:
        answer = ask(
            f"записать T_cap {profile.capture_latency_ms:.2f} мс "
            f"в {target.name}? [y/N] "
        )
        if answer.strip().lower() not in ("y", "yes", "д", "да"):
            out("профиль не записан")
            return 2
    written = save_profile(target, profile)
    out(f"профиль записан: {written}")
    saved_overlay = overlay_file(config_path)
    saved_profiles = load_profiles(saved_overlay) if saved_overlay else [profile]
    out(
        format_capture_latency_state(
            capture_latency_state(
                component.get("capture_latency_ms"),
                saved_profiles,
                device_id,
                device_properties=properties,
            )
        )
    )
    out(
        "capture_latency_ms в конфиге оставьте null: overlay применяется только "
        "при null, а явное число перекрывает калибровку"
    )
    return 0


__all__ = [
    "find_audio_stream_component",
    "format_summary",
    "format_table",
    "main",
    "settings_from_component",
]
