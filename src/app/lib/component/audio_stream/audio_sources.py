"""Список источников захвата PulseAudio (для выбора в редакторе).

Qt-free: subprocess `pactl list sources` с таймаутом. Возвращает
источники, разделённые на мониторы выходных устройств (имена с
``.monitor`` — захват выходного микса) и физические входы
(микрофоны). Отсутствие pactl/PulseAudio — не ошибка: пустой список
и человекочитаемая причина.
"""

import logging
import shutil
import subprocess
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_TIMEOUT_SEC = 5


@dataclass(frozen=True)
class PulseSource:
    """Источник захвата PulseAudio."""

    name: str
    description: str
    is_monitor: bool


@dataclass(frozen=True)
class PulseSourcesResult:
    """Результат опроса: источники + причина пустоты (None — ок)."""

    sources: list[PulseSource]
    # человекочитаемая причина, если список пуст (нет pactl/PulseAudio)
    problem: str | None = None


def _parse_sources(text: str) -> list[PulseSource]:
    """Разобрать вывод `pactl list sources` (полный, не short).

    Блоки источника начинаются со строки 'Source #N'; имена —
    'Name: ...', описания — 'Description: ...'.
    """
    sources: list[PulseSource] = []
    name: str | None = None
    description = ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("Source #"):
            if name is not None:
                sources.append(_make_source(name, description))
            name, description = None, ""
            continue
        if stripped.startswith("Name:"):
            name = stripped[len("Name:") :].strip()
        elif stripped.startswith("Description:"):
            description = stripped[len("Description:") :].strip()
    if name is not None:
        sources.append(_make_source(name, description))
    return sources


def _make_source(name: str, description: str) -> PulseSource:
    return PulseSource(
        name=name,
        description=description or name,
        is_monitor=name.endswith(".monitor"),
    )


def list_pulse_sources() -> PulseSourcesResult:
    """Опросить источники захвата PulseAudio.

    Returns:
        Источники (мониторы первыми) + причина пустоты, если опрос
        не удался (pactl не установлен, PulseAudio не отвечает).
    """
    pactl = shutil.which("pactl")
    if pactl is None:
        return PulseSourcesResult([], problem="pactl not found (PulseAudio tools)")
    try:
        result = subprocess.run(
            [pactl, "list", "sources"],
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_SEC,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        logger.warning("pactl list sources failed: %s", error)
        return PulseSourcesResult([], problem=f"pactl failed: {error}")
    if result.returncode != 0:
        reason = (result.stderr or result.stdout or "").strip() or (
            f"exit code {result.returncode}"
        )
        return PulseSourcesResult([], problem=f"pactl error: {reason}")
    sources = _parse_sources(result.stdout)
    sources.sort(key=lambda source: not source.is_monitor)  # мониторы первыми
    return PulseSourcesResult(sources)


def list_wasapi_sources() -> PulseSourcesResult:
    """Опросить WASAPI-устройства захвата (loopback + физические входы).

    Windows-путь для source=wasapi: библиотека soundcard. Loopback
    (захват выходного микса) помечается is_monitor=True — аналогично
    pulse-мониторам. Нет soundcard/ошибка — не крах: пустой список
    и человекочитаемая причина.
    """
    try:
        import soundcard as sc
    except Exception as error:  # pylint: disable=broad-except
        logger.warning("soundcard import failed: %s", error)
        return PulseSourcesResult([], problem=f"soundcard unavailable: {error}")
    try:
        microphones = sc.all_microphones(include_loopback=True)
    except Exception as error:  # pylint: disable=broad-except
        logger.warning("soundcard enumeration failed: %s", error)
        return PulseSourcesResult([], problem=f"soundcard failed: {error}")
    sources = [
        PulseSource(
            name=mic.name,
            description=mic.name,
            is_monitor=bool(getattr(mic, "isloopback", False)),
        )
        for mic in microphones
    ]
    sources.sort(key=lambda source: not source.is_monitor)  # loopback первыми
    return PulseSourcesResult(sources)


def list_capture_sources(source: str) -> PulseSourcesResult:
    """Список устройств захвата по выбору источника: pulse | wasapi."""
    if source == "wasapi":
        return list_wasapi_sources()
    return list_pulse_sources()


@dataclass(frozen=True)
class ProbeResult:
    """Результат пробного захвата (AS3)."""

    # "signal" | "silence" | "error"
    status: str
    max_amplitude: float
    # человеческая деталь: причина ошибки / подсказка про тишину
    message: str


def _probe_wasapi(
    device: str | None,
    duration: float,
    sample_rate: int,
) -> ProbeResult:
    """Пробный WASAPI-захват (2 с) через soundcard: сигнал/тишина/ошибка."""
    import time

    import numpy as np

    from .audio_source import WasapiLoopbackSource

    wasapi = WasapiLoopbackSource(
        sample_rate=sample_rate, chunk_size=1024, device=device
    )
    max_amplitude = 0.0
    deadline = time.monotonic() + duration
    got_data = False
    try:
        for chunk in wasapi.chunks():
            got_data = True
            if chunk.size:
                max_amplitude = max(max_amplitude, float(np.max(np.abs(chunk))))
            if time.monotonic() >= deadline:
                break
    except Exception as error:  # pylint: disable=broad-except
        return ProbeResult("error", 0.0, str(error))
    finally:
        wasapi.stop()
    if not got_data:
        return ProbeResult(
            "error", 0.0, "no capture data (device not found or blocked)"
        )
    if max_amplitude < 0.005:
        return ProbeResult(
            "silence",
            max_amplitude,
            "no audio; loopback may be suspended — play something",
        )
    return ProbeResult("signal", max_amplitude, "")


def probe_capture(
    device: str | None,
    duration: float = 2.0,
    sample_rate: int = 44100,
    source: str = "pulse",
) -> ProbeResult:
    """Пробный захват устройства (2 с): есть сигнал / тишина / ошибка.

    pulse — тот же путь, что AudioSource: parec --raw float32le mono,
    --device (@DEFAULT_MONITOR@ при None), --latency-msec=30. wasapi —
    soundcard recorder loopback-микрофона. Выполняется в worker-потоке
    (вызывающий код — AsyncTask), захват гасится по истечении duration.
    """
    if source == "wasapi":
        return _probe_wasapi(device, duration, sample_rate)
    import time

    import numpy as np

    cmd = [
        "parec",
        "--raw",
        "--format=float32le",
        "--rate",
        str(sample_rate),
        "--channels=1",
    ]
    # без device parec пишет ДЕФОЛТНЫЙ SOURCE (микрофон!), а не выходной
    # микс — принудительно монитор дефолтного sink'а (см. AudioSource)
    cmd[2:2] = ["--device", device or "@DEFAULT_MONITOR@"]
    cmd[2:2] = ["--latency-msec=30"]
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as error:
        return ProbeResult("error", 0.0, str(error))
    max_amplitude = 0.0
    deadline = time.monotonic() + duration
    got_data = False
    try:
        stream = process.stdout
        assert stream is not None
        while time.monotonic() < deadline:
            chunk = stream.read(4096 * 4)
            if not chunk:
                break  # parec умер (например, устройство не найдено)
            got_data = True
            samples = np.frombuffer(chunk, dtype=np.float32)
            if samples.size:
                max_amplitude = max(max_amplitude, float(np.max(np.abs(samples))))
    finally:
        process.kill()
        process.wait(timeout=_TIMEOUT_SEC)
    if not got_data:
        stderr = ""
        if process.stderr is not None:
            stderr = (process.stderr.read() or b"").decode(errors="replace").strip()
        reason = stderr or f"parec exited with code {process.returncode}"
        return ProbeResult("error", 0.0, reason)
    if max_amplitude < 0.005:
        return ProbeResult(
            "silence",
            max_amplitude,
            "no audio; if this is a monitor it may be suspended — play something",
        )
    return ProbeResult("signal", max_amplitude, "")


__all__ = [
    "ProbeResult",
    "PulseSource",
    "PulseSourcesResult",
    "list_capture_sources",
    "list_pulse_sources",
    "list_wasapi_sources",
    "probe_capture",
]
