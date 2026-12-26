"""Проба источников задержки захвата: что платформа отдаёт без лупбэка.

Запускает БОЕВОЙ захват (``PulseAudioMonitorSource`` — тот же parec с тем же
``latency_msec``) и смотрит, что про наш стрим пишет PulseAudio/pulse-слой:
``buffer_latency_usec``, ``source_latency_usec``, метод ресемплинга, имя
сервера. Критерий различения гипотез: на классическом PulseAudio эти поля
несут числа, на PipeWire через pulse-слой — 0.0 (замер 2026-12-26), и 0.0
означает «платформа чисел не отдаёт», а не «задержка ноль».

Запуск:

    PYTHONPATH=src .venv/bin/python scripts/latency_sources_probe.py \
        --latency-msec 30 --seconds 2
"""

import argparse
import json
import subprocess
import sys
import time

from app.lib.component.audio_stream.audio_source import PulseAudioMonitorSource


def pactl_json(args: list[str]) -> object | None:
    """Вызвать ``pactl -f json`` и разобрать ответ (None — pactl недоступен)."""
    try:
        result = subprocess.run(
            ["pactl", "-f", "json", *args],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"pactl {args}: {error}")
        return None
    if result.returncode != 0:
        print(f"pactl {args}: exit {result.returncode}: {result.stderr.strip()}")
        return None
    try:
        return json.loads(result.stdout or "null")
    except json.JSONDecodeError as error:
        print(f"pactl {args}: bad json: {error}")
        return None


def server_name() -> str:
    """Имя сервера (PipeWire/Speaker) и строка подключения."""
    info = pactl_json(["info"])
    if not isinstance(info, dict):
        return "unknown"
    return str(info.get("server_name") or info.get("server_string") or "unknown")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--latency-msec", type=int, default=30)
    parser.add_argument("--device", default=None)
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--rate", type=int, default=44100)
    parser.add_argument("--chunk-size", type=int, default=512)
    args = parser.parse_args()

    print(f"server: {server_name()}")

    source = PulseAudioMonitorSource(
        sample_rate=args.rate,
        chunk_size=args.chunk_size,
        device=args.device,
        latency_msec=args.latency_msec,
    )
    source.start()
    chunks = source.chunks()
    started = time.monotonic()
    deadline = started + args.seconds
    samples = 0
    outputs: object | None = None
    try:
        while time.monotonic() < deadline:
            chunk = next(chunks)
            samples += len(chunk)
            # стрим живёт только во время захвата: pactl видит его лишь сейчас
            if outputs is None and time.monotonic() - started > 0.5:
                outputs = pactl_json(["list", "source-outputs"])
    finally:
        source.stop()
    print(
        f"capture: {samples} samples in {args.seconds:.1f} s "
        f"(rate {args.rate}, quantum {args.latency_msec} ms, device {args.device!r})"
    )

    if not isinstance(outputs, list) or not outputs:
        print("source-outputs: нет (стрим уже закрыт или pactl не видит его)")
        return 1
    parec_streams = [
        entry
        for entry in outputs
        if str(entry.get("properties", {}).get("application.name")) == "parec"
    ]
    if not parec_streams:
        print(f"source-outputs: {len(outputs)} стримов, своего (parec) нет")
    for entry in parec_streams or outputs:
        props = entry.get("properties", {}) or {}
        print(
            f"source-output {entry.get('index')} "
            f"app={props.get('application.name')!r} "
            f"device={props.get('device')!r} "
            f"buffer_latency_usec={entry.get('buffer_latency_usec')} "
            f"source_latency_usec={entry.get('source_latency_usec')} "
            f"resample={entry.get('resample_method')} "
            f"corked={entry.get('corked')}"
        )
    measured = [
        float(entry.get("buffer_latency_usec") or 0.0)
        + float(entry.get("source_latency_usec") or 0.0)
        for entry in parec_streams
    ]
    if not measured or all(value == 0.0 for value in measured):
        print(
            "вывод: платформа задержку через pactl НЕ отдаёт "
            "(0.0 — не «ноль», а «числа нет»)"
        )
    else:
        print(f"вывод: платформа отдаёт задержку, usec: {measured}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
