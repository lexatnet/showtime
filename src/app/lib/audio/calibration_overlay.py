"""Overlay-файл калибровки: ``<config-stem>.calibration.json`` рядом с конфигом.

Калибровка машинная и пер-устройство, поэтому живёт отдельно от
пользовательского конфига: конфиг правят руками и редактором, он может лежать
в git, а сброс калибровки — это удаление файла, не трогающее правки.

Правила:

- приоритет у конфига: явно заданный ``capture_latency_ms`` главнее overlay
  (что видно в файле — то и работает), overlay заполняет только ``null``;
- профиль применяется, только если его ``device_id`` совпадает с текущим
  устройством; иначе значение не берётся молча, а помечается как «измерено на
  другом устройстве»;
- запись атомарная (temp + rename) в каталог конфига; каталог только для
  чтения — писать в пользовательский app-data и логировать, куда именно.
"""

import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig

from .latency_calibration import (
    OVERLAY_VERSION,
    CalibrationProfile,
    capture_latency_state,
    format_capture_latency_state,
    is_bluetooth_device,
    profile_matches,
)

logger = logging.getLogger(__name__)

OVERLAY_SUFFIX = ".calibration.json"

_PACTL_TIMEOUT_SEC = 5
# имя устройства по умолчанию, когда платформа его не сообщает: строка
# совпадает у калибровки и у рантайма, поэтому профиль остаётся применимым
DEFAULT_PULSE_MONITOR = "@DEFAULT_MONITOR@"
DEFAULT_WASAPI_DEVICE = "@DEFAULT_LOOPBACK@"
SYNTH_DEVICE = "synth"

_default_sink_cache: dict[str, str] = {}
_device_properties_cache: dict[str, dict | None] = {}


def overlay_path(config_file_path: str | Path) -> Path:
    """Путь overlay-файла для конфига: stem + ``.calibration.json``."""
    config_path = Path(config_file_path)
    return config_path.with_name(config_path.stem + OVERLAY_SUFFIX)


def default_app_data_dir() -> Path:
    """Каталог app-data пользователя: запасное место для overlay-файла."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "showtime"
    if os.environ.get("XDG_DATA_HOME"):
        return Path(os.environ["XDG_DATA_HOME"]) / "showtime"
    return Path.home() / ".local" / "share" / "showtime"


def load_profiles(path: str | Path) -> list[CalibrationProfile]:
    """Прочитать профили overlay-файла.

    Отсутствие или порча файла калибровку не роняет: пустой список и запись в
    лог. Битые отдельные записи пропускаются, остальные остаются рабочими.
    """
    file_path = Path(path)
    if not file_path.exists():
        return []
    try:
        with open(file_path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError) as error:
        logger.warning("calibration overlay %s unreadable: %s", file_path, error)
        return []
    raw_profiles = data.get("profiles") if isinstance(data, dict) else None
    if not isinstance(raw_profiles, list):
        logger.warning("calibration overlay %s has no profiles list", file_path)
        return []
    profiles: list[CalibrationProfile] = []
    for raw in raw_profiles:
        if not isinstance(raw, dict):
            continue
        try:
            profiles.append(CalibrationProfile.from_dict(raw))
        except ValueError as error:
            logger.warning("calibration profile skipped: %s", error)
    return profiles


def dump_overlay(profiles: list[CalibrationProfile]) -> dict:
    """Тело overlay-файла: версия формата и список профилей."""
    return {
        "version": OVERLAY_VERSION,
        "profiles": [profile.to_dict() for profile in profiles],
    }


def save_profile(
    path: str | Path,
    profile: CalibrationProfile,
    app_data_dir: Path | None = None,
) -> Path:
    """Записать профиль в overlay: заменить запись того же устройства.

    Запись атомарная (temp в том же каталоге + ``os.replace``), чтобы
    прерванный запуск не оставил полуфайл. Каталог только для чтения —
    профиль уходит в app-data, путь логируется и возвращается: UI обязан
    показать пользователю фактическое место.

    Returns:
        Путь, в который записан профиль (может отличаться от запрошенного).
    """
    target = Path(path)
    profiles = [
        item for item in load_profiles(target) if item.device_id != profile.device_id
    ]
    profiles.append(profile)
    payload = json.dumps(dump_overlay(profiles), ensure_ascii=False, indent=2) + "\n"
    try:
        _atomic_write(target, payload)
        return target
    except OSError as error:
        fallback_dir = app_data_dir or default_app_data_dir()
        fallback = fallback_dir / target.name
        logger.warning(
            "calibration overlay %s is not writable (%s) — writing to %s",
            target,
            error,
            fallback,
        )
        try:
            _atomic_write(fallback, payload)
        except OSError as fallback_error:
            raise OSError(
                f"cannot write calibration overlay: {target} ({error}), "
                f"{fallback} ({fallback_error})"
            ) from fallback_error
        return fallback


def overlay_file(config_file_path: str | Path) -> Path | None:
    """Существующий overlay-файл конфига: рядом с конфигом или в app-data.

    Запись пытается лечь рядом с конфигом, а при каталоге только для чтения
    уходит в app-data (``save_profile``); читать надо оба места, иначе
    профиль «записан», но никогда не применяется.
    """
    primary = overlay_path(config_file_path)
    if primary.exists():
        return primary
    fallback = default_app_data_dir() / primary.name
    return fallback if fallback.exists() else None


def remove_profile(
    path: str | Path,
    device_id: str,
    app_data_dir: Path | None = None,
) -> bool:
    """Удалить из overlay профиль устройства (сброс калибровки).

    Сброс — это удаление записи СВОЕГО устройства: профили других устройств и
    пользовательский конфиг не трогаются. Когда записей не осталось, файл
    удаляется целиком — «калибровки нет» и «калибровка пустая» не должны
    отличаться.

    Returns:
        ``True``, если запись была и удалена; ``False`` — профиля не было.
    """
    target = Path(path)
    if not target.exists():
        fallback = (app_data_dir or default_app_data_dir()) / target.name
        if not fallback.exists():
            return False
        return remove_profile(fallback, device_id, app_data_dir)
    profiles = load_profiles(target)
    kept = [item for item in profiles if not profile_matches(item, device_id)]
    if len(kept) == len(profiles):
        return False
    if not kept:
        try:
            target.unlink()
        except OSError as error:
            logger.warning("calibration overlay %s is not removable: %s", target, error)
            return False
        logger.info("calibration overlay %s removed: no profiles left", target)
        return True
    payload = json.dumps(dump_overlay(kept), ensure_ascii=False, indent=2) + "\n"
    try:
        _atomic_write(target, payload)
    except OSError as error:
        fallback_dir = app_data_dir or default_app_data_dir()
        logger.warning(
            "calibration overlay %s is not writable (%s) — writing to %s",
            target,
            error,
            fallback_dir,
        )
        _atomic_write(fallback_dir / target.name, payload)
    return True


def _atomic_write(target: Path, payload: str) -> None:
    """Записать текст атомарно: temp в каталоге цели → fsync → replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(
        prefix=target.name + ".", suffix=".tmp", dir=str(target.parent)
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(payload)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def resolve_default_pulse_sink() -> str | None:
    """Имя sink'а по умолчанию (для идентификатора устройства), кэш на процесс."""
    if "default" in _default_sink_cache:
        return _default_sink_cache["default"] or None
    pactl = shutil.which("pactl")
    sink: str | None = None
    if pactl is not None:
        try:
            result = subprocess.run(
                [pactl, "get-default-sink"],
                capture_output=True,
                text=True,
                timeout=_PACTL_TIMEOUT_SEC,
                check=False,
            )
            if result.returncode == 0:
                sink = (result.stdout or "").strip() or None
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.warning("pactl get-default-sink failed: %s", error)
    _default_sink_cache["default"] = sink or ""
    return sink


def resolve_device_id(source: str, device: str | None) -> str:
    """Идентификатор устройства для профиля калибровки.

    Явный ``device`` берётся как есть; ``null`` у pulse разворачивается в
    ``<default-sink>.monitor`` — иначе смена sink'а не отличила бы профили
    разных устройств. Платформа не сообщает имя — остаётся строка-заглушка,
    одинаковая у калибровки и рантайма.
    """
    if device:
        return device
    if source == "pulse":
        sink = resolve_default_pulse_sink()
        return f"{sink}.monitor" if sink else DEFAULT_PULSE_MONITOR
    if source == "wasapi":
        return DEFAULT_WASAPI_DEVICE
    return SYNTH_DEVICE


def device_properties(device_id: str) -> dict | None:
    """Свойства устройства из ``pactl`` (sink или source), кэш на процесс.

    Идентификатор профиля — имя sink'а с суффиксом ``.monitor``, а в списке
    ``sinks`` имя идёт без суффикса: сверяем оба варианта. Платформа не
    ответила (нет ``pactl``, нет такого устройства) — ``None``, и вызывающий
    остаётся на проверке по имени.
    """
    if not device_id:
        return None
    if device_id in _device_properties_cache:
        return _device_properties_cache[device_id]
    properties = _query_device_properties(device_id)
    _device_properties_cache[device_id] = properties
    return properties


def _query_device_properties(device_id: str) -> dict | None:
    """Один проход по ``pactl -f json list sinks|sources`` за свойствами."""
    pactl = shutil.which("pactl")
    if pactl is None:
        return None
    wanted = {device_id, device_id.removesuffix(".monitor")}
    for kind in ("sinks", "sources"):
        try:
            result = subprocess.run(
                [pactl, "-f", "json", "list", kind],
                capture_output=True,
                text=True,
                timeout=_PACTL_TIMEOUT_SEC,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.warning("pactl list %s failed: %s", kind, error)
            return None
        if result.returncode != 0:
            continue
        try:
            entries = json.loads(result.stdout or "[]")
        except ValueError:
            continue
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            if str(entry.get("name", "")) in wanted:
                properties = entry.get("properties")
                return properties if isinstance(properties, dict) else {}
    return None


def apply_overlay(
    components: list,
    config_file_path: str | Path,
    device_resolver=resolve_device_id,
    properties_resolver=device_properties,
) -> list[str]:
    """Заполнить ``capture_latency_ms`` из overlay там, где он ``None``.

    Вызывается после загрузки конфига; значения конфига не перезаписываются.
    Файла нет — ничего не происходит (и ``pactl`` не опрашивается).

    Returns:
        Заметки о применённых и непринятых профилях — для лога и UI.
    """
    path = overlay_file(config_file_path)
    if path is None:
        return []
    profiles = load_profiles(path)
    if not profiles:
        return []
    notes: list[str] = []
    for component in components:
        if not isinstance(component, AudioStreamComponentConfig):
            continue
        device_id = device_resolver(component.source, component.device)
        state = capture_latency_state(component.capture_latency_ms, profiles, device_id)
        if state.origin == "calibration" and not is_bluetooth_device(device_id):
            # свойства pactl — subprocess, поэтому спрашиваем только когда
            # профиль применяется и имя устройства нейтральное (bluetooth по
            # имени bluez_* видно и без запроса)
            state = capture_latency_state(
                component.capture_latency_ms,
                profiles,
                device_id,
                device_properties=properties_resolver(device_id),
            )
        if state.value is not None and state.origin == "calibration":
            component.capture_latency_ms = state.value
            notes.append(
                f"{component.name}: {format_capture_latency_state(state)} "
                f"({path.name}, устройство {device_id})"
            )
        elif state.origin == "foreign_device":
            foreign = sorted({item.device_id for item in profiles})
            note = (
                f"{component.name}: калибровка снята на другом устройстве "
                f"({', '.join(foreign)}), текущее {device_id} — применён "
                "дефолт по типу источника"
            )
            if state.is_bluetooth:
                note += "; устройство bluetooth: задержка плавает, phase малопригоден"
            notes.append(note)
    for note in notes:
        logger.info("calibration: %s", note)
    return notes


__all__ = [
    "DEFAULT_PULSE_MONITOR",
    "DEFAULT_WASAPI_DEVICE",
    "OVERLAY_SUFFIX",
    "SYNTH_DEVICE",
    "apply_overlay",
    "default_app_data_dir",
    "device_properties",
    "dump_overlay",
    "load_profiles",
    "overlay_file",
    "overlay_path",
    "remove_profile",
    "resolve_default_pulse_sink",
    "resolve_device_id",
    "save_profile",
]
