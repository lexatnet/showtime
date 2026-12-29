"""Сгенерировать клик-трек для живой проверки осциллограммы и тапа.

120 BPM, 180 секунд, каждый четвёртый удар — акцент (громче и выше):
aubio получает и онсеты, и разную силу удара.

Треки не лежат в репозитории (16 MB на файл) — генерируются по месту.

Запуск из корня репозитория:

    .venv/bin/python scripts/make_click.py [--out путь] [--bpm 120]

Стандартные пути проб — `.tmp/live-check/click-120.wav` и `click-90.wav`
(каталог gitignored, создать при необходимости).
"""

import argparse
import os
import wave

import numpy as np

RATE = 44100


def main() -> int:
    """Сгенерировать клик-трек и напечатать его параметры.

    Returns:
        Код возврата: 0 — файл записан.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=".tmp/live-check/click-120.wav")
    parser.add_argument("--bpm", type=float, default=120.0)
    parser.add_argument("--seconds", type=float, default=180.0)
    parser.add_argument("--accent-every", type=int, default=4)
    args = parser.parse_args()

    beat = 60.0 / args.bpm
    count = int(args.seconds / beat) + 1
    total = int(args.seconds * RATE)
    audio = np.zeros(total, dtype=np.float32)

    for i in range(count):
        start = int(i * beat * RATE)
        if start >= total:
            break
        accent = args.accent_every > 0 and i % args.accent_every == 0
        length = int((0.06 if accent else 0.03) * RATE)
        length = min(length, total - start)
        t = np.arange(length) / RATE
        freq = 1800.0 if accent else 1200.0
        amp = 0.9 if accent else 0.45
        click = amp * np.sin(2 * np.pi * freq * t) * np.exp(-t / 0.008)
        audio[start : start + length] += click.astype(np.float32)

    peak = float(np.max(np.abs(audio))) or 1.0
    audio = (audio / peak * 0.95).astype(np.float32)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with wave.open(args.out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((audio * 32767).astype(np.int16).tobytes())

    print(
        f"ok: {args.out}, {args.seconds:.0f}s, {args.bpm:.0f} BPM, "
        f"beats={count}, accents every {args.accent_every}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
