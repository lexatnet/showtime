r"""Живая приёмка порядка темпа по тапу: защёлка уровня, полоса и OFF_GRID.

Сценарий (музыка в цикле, тап — через настоящий слот `main-ui.tap_tempo()`):

1. клик 120 BPM, тап 56 → детекция устаканивается, выбирается множитель
   (ожидается `1/2`), сетка идёт на защёлку 60 BPM;
2. трек меняется на клик 90 БЕЗ тапа → сетка держит защёлку, детекция уходит
   за полосу и получает вердикт `OFF_GRID` (на осциллограмме свой цвет);
3. тап 90 → пере-защёлка, сетка идёт на 90 BPM.

Печатает: тап, окно устаканивания (множитель, защёлка), период и BPM сетки
по секундам, распределение вердиктов по фазам, PNG кадров осциллограммы.

Клик-треки нужны локальные (gitignored, в репозитории не лежат):
`.tmp/live-check/click-120.wav` и `click-90.wav`. Генератор:

    .venv/bin/python scripts/make_click.py --bpm 120 --out .tmp/live-check/click-120.wav
    .venv/bin/python scripts/make_click.py --bpm 90 --out .tmp/live-check/click-90.wav

Запуск из корня репозитория (нужны pw-play и живой monitor-источник):

    QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python \\
        scripts/tap_octave_probe.py --seconds-a 40 --seconds-b 16 --seconds-c 24

Прогон идёт ~80 с и всё это время печатает состояние сетки раз в секунду;
`--seconds-a` меньше 40 защёлку не успевает — на monitor-пути нужно 5 ПРИНЯТЫХ
битов после тапа.
"""

# pylint: disable=protected-access
# Проба лезет в приватные поля компонента намеренно: тап/защёлку иначе не снять.

import argparse
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from types import SimpleNamespace

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication

from app.lib.args.logging_level import LoggingLevel
from app.lib.config.config import Config
from app.lib.dto.component.beats_stream.phase_feedback import PhaseVerdict
from app.lib.host import Host
from app.ui.theme import load_theme

RATE = 44100
OVERLAY = {
    "layout": {
        "type": "grid",
        "rows": [{"row": 0, "stretch_factor": 1}],
        "columns": [{"column": 0, "stretch_factor": 1}],
        "areas": [{"name": "wave", "row": 0, "column": 0}],
    },
    "widgets": [{"type": "waveform_info", "area": "wave"}],
}


def make_config() -> dict:
    """Копия phase-тика (как `showtime-config.phase.example.json`), без хаков.

    `bpm_min` намеренно ниже тапа 56: иначе клок зажмёт период тапа в 60 BPM
    и живая приёмка примера владельца будет врать про полосу.
    """
    return {
        "components": [
            {
                "type": "audio_stream",
                "name": "main-audio-stream",
                "source": "pulse",
                "device": None,
                "sample_rate": RATE,
                "latency_msec": 10,
            },
            {
                "type": "beats_stream_timeline",
                "name": "main-beats-stream",
                "bpm": 100.0,
                "bpm_min": 40.0,
                "bpm_max": 220.0,
                "patterns": {"p": [1, 1, 1, 1]},
                "flow": ["p"],
                "hooks": {},
                "audio_sync": "phase",
                "tap_band": 0.10,
            },
            {
                "type": "ui_main",
                "name": "main-ui",
                "main_window": {"overlay": OVERLAY},
            },
        ],
        "connections": [
            {
                "protocols": ["beats_stream"],
                "sources": ["main-beats-stream"],
                "targets": ["main-ui"],
            },
            {
                "protocols": ["beats_stream"],
                "sources": ["main-audio-stream"],
                "targets": ["main-ui"],
            },
            {
                "protocols": ["audio_control"],
                "sources": ["main-ui"],
                "targets": ["main-audio-stream"],
            },
            {
                "protocols": ["beats_stream_control"],
                "sources": ["main-ui"],
                "targets": ["main-beats-stream", "main-audio-stream"],
            },
            {
                "protocols": ["beats_stream_timeline_control"],
                "sources": ["main-ui"],
                "targets": ["main-beats-stream"],
            },
            {
                "protocols": ["audio_clock"],
                "sources": ["main-audio-stream"],
                "targets": ["main-beats-stream"],
            },
        ],
    }


def start_loop(path: str) -> subprocess.Popen:
    """pw-play в цикле в своей группе процессов (гасится killpg)."""
    command = f"while :; do pw-play {shlex.quote(path)}; done"
    return subprocess.Popen(
        ["bash", "-c", command],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def stop_loop(process: subprocess.Popen | None) -> None:
    """Погасить цикл воспроизведения вместе с дочерними pw-play."""
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)


def mark_unlinked_control_channels(host: Host) -> None:
    """Пометить готовыми control-каналы, у которых в конфиге пробы нет цели.

    UI на `host_connected` шлёт `signal_get_state` в `slides_stream_control`, а
    компонента `slides_stream` в этой пробе нет. Без пометки канал шумит
    `ExceptionChannelNotReady` из логгера и трейсбэком из Qt-слота — это
    ожидаемый шум конфига пробы, а не ошибка запуска. Эмит без получателей
    безопасен; связывать ради тишины настоящий `slides_stream` нельзя — он
    требует `slides_source`, и шум переезжает туда.
    """
    ui = host.components.get_by_name("main-ui")
    ui.slides_stream_control_channel.mark_linking_complete()


class Probe:
    """Состояние прогона: тапы, вердикты, ряды периодов и кадры."""

    def __init__(self, host: Host) -> None:
        self.host = host
        self.ui = host.components.get_by_name("main-ui")
        self.timeline = host.components.get_by_name("main-beats-stream")
        self.audio = host.components.get_by_name("main-audio-stream")
        self.widget = self.ui.ui_main_window._overlay_factory.widget_registry.get(
            "waveform_info"
        )
        self.taps: list[tuple[float, float | None]] = []
        self.verdicts: list[PhaseVerdict] = []
        self.widget_calls: list[PhaseVerdict] = []
        self.period_rows: list[tuple[float, float, float, float]] = []
        self.phase_marks: list[tuple[str, int]] = []
        self.widget_marks: list[tuple[str, int]] = []
        self.phase_times: list[tuple[str, float]] = []
        self._wrap_feedback()

    def _wrap_feedback(self) -> None:
        """Собрать вердикты петли (их отправляет таймлайн в UI)."""
        original = self.timeline._send_phase_feedback

        def wrapped(timing) -> None:
            self.verdicts.append(self.timeline.beat_clock.last_verdict)
            original(timing)

        self.timeline._send_phase_feedback = wrapped
        original_widget = self.widget.on_phase_feedback

        def widget_wrapped(feedback) -> None:
            self.widget_calls.append(feedback.verdict)
            original_widget(feedback)

        self.widget.on_phase_feedback = widget_wrapped

    def mark_phase(self, name: str, started: float) -> None:
        self.phase_marks.append((name, len(self.verdicts)))
        self.widget_marks.append((name, len(self.widget_calls)))
        self.phase_times.append((name, time.monotonic() - started))

    def phase_verdicts(self, name: str) -> Counter:
        index = [phase for phase, _ in self.phase_marks].index(name)
        start = self.phase_marks[index][1]
        end = (
            self.phase_marks[index + 1][1]
            if index + 1 < len(self.phase_marks)
            else len(self.verdicts)
        )
        return Counter(verdict.name for verdict in self.verdicts[start:end])

    def tap(self) -> None:
        self.ui.tap_tempo()
        receptor = self.ui.tap_receptor
        self.taps.append((time.monotonic(), receptor.bpm))

    def sample(self, started: float) -> None:
        clock = self.timeline.beat_clock
        self.period_rows.append(
            (
                time.monotonic() - started,
                clock.period_ns / 1e6,
                clock.bpm,
                clock.latched_bpm or 0.0,
            )
        )

    def latch_state(self) -> dict:
        latch = self.timeline._latch
        clock = self.timeline.beat_clock
        return {
            "latch_present": latch is not None,
            "reference_bpm": round(latch.reference_bpm, 2) if latch else None,
            "latched": bool(latch and latch.latched),
            "factor": str(latch.factor) if latch and latch.factor else None,
            "latched_bpm": (
                round(latch.latched_bpm, 2) if latch and latch.latched_bpm else None
            ),
            "clock_latched_bpm": (
                round(clock.latched_bpm, 2) if clock.latched_bpm else None
            ),
            "clock_period_ms": round(clock.period_ns / 1e6, 1),
            "clock_bpm": round(clock.bpm, 2),
            "base_bpm": round(clock.base_bpm, 2),
            "locked": clock.locked,
            "accepted_beats": clock.accepted_beats,
        }

    def phase_widget_verdicts(self, name: str) -> Counter:
        """Что доехало до виджета за фазу (вызовы on_phase_feedback)."""
        index = [phase for phase, _ in self.widget_marks].index(name)
        start = self.widget_marks[index][1]
        end = (
            self.widget_marks[index + 1][1]
            if index + 1 < len(self.widget_marks)
            else len(self.widget_calls)
        )
        return Counter(verdict.name for verdict in self.widget_calls[start:end])

    def widget_map_verdicts(self) -> Counter:
        """Снимок карты вердиктов виджета: живые только для битов в буфере."""
        return Counter(verdict.name for verdict in self.widget._verdicts.values())

    def save_frame(self, path: str) -> None:
        if self.widget is None:
            print("waveform_info не создан — кадр не снят")
            return
        self.widget.grab().save(path)
        print(f"кадр сохранён: {path}")

    def run_phase(
        self,
        seconds: float,
        *,
        label: str,
        tap_bpm: float | None = None,
        taps: int = 0,
        started: float,
    ) -> None:
        """Крутить event-loop фазы и «тапать» с реальным интервалом.

        Печатает состояние сетки раз в секунду: иначе прогон выглядит
        зависанием на минуту с лишним (весь итог печатается в конце).
        """
        print(
            f"--- фаза {label}: {seconds:.0f} с, тап "
            f"{'нет' if not taps else f'{tap_bpm:g} x{taps}'}",
            flush=True,
        )
        clock_end = time.monotonic() + seconds
        tap_at = time.monotonic() + 1.0 if taps else float("inf")
        interval = 60.0 / tap_bpm if tap_bpm else 0.0
        remaining = taps
        next_sample = time.monotonic()
        while time.monotonic() < clock_end:
            now = time.monotonic()
            if remaining > 0 and now >= tap_at:
                self.tap()
                tap = self.taps[-1][1]
                print(
                    f"    тап: {round(tap, 2) if tap is not None else 'мало тапов'}"
                    f" BPM, осталось {remaining - 1}",
                    flush=True,
                )
                remaining -= 1
                tap_at = now + interval
            if now >= next_sample:
                self.sample(started)
                row = self.period_rows[-1]
                print(
                    f"    t+{row[0]:5.1f} с: {row[1]:7.1f} мс {row[2]:7.2f} BPM"
                    f" защёлка={row[3]:6.2f}",
                    flush=True,
                )
                next_sample += 1.0
            QCoreApplication.processEvents()
            time.sleep(0.002)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--click-a", default=".tmp/live-check/click-120.wav")
    parser.add_argument("--click-b", default=".tmp/live-check/click-90.wav")
    parser.add_argument("--tap-bpm", type=float, default=56.0)
    parser.add_argument("--tap-bpm-b", type=float, default=90.0)
    parser.add_argument("--taps", type=int, default=5)
    parser.add_argument("--seconds-a", type=float, default=26.0)
    parser.add_argument("--seconds-b", type=float, default=16.0)
    parser.add_argument("--seconds-c", type=float, default=22.0)
    parser.add_argument(
        "--png-dir", default=os.path.expanduser("~/.hermes/cache/scratch")
    )
    args = parser.parse_args()

    for path in (args.click_a, args.click_b):
        if not os.path.exists(path):
            print(f"нет клик-трека: {path}")
            return 1

    app = QApplication.instance() or QApplication([])
    # тёмная тема — как в приложении: на светлой палитре цвета вердиктов не читаются
    load_theme(app, "dark")
    fd, cfg_path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(make_config(), file)

    host = Host(
        config=Config(
            SimpleNamespace(
                config_file_path=cfg_path,
                logging_level=LoggingLevel.ERROR,
                gui=False,
            )
        ),
        app=app,
    )
    mark_unlinked_control_channels(host)
    print(
        "прогон ~"
        f"{args.seconds_a + args.seconds_b + args.seconds_c + 2:.0f} с: "
        "музыка в цикле идёт в ТЕКУЩИЙ default sink, "
        "состояние сетки печатается раз в секунду",
        flush=True,
    )
    host.run()
    probe = Probe(host)
    if probe.widget is None:
        print("waveform_info не создан — проверь конфиг оверлея")
        return 1

    probe.ui._request_audio_waveform_if_needed()
    probe.audio.set_waveform_enabled(True)
    probe.audio.start()
    probe.timeline.start()
    started = time.monotonic()
    player = None
    try:
        # фаза A: музыка 120 BPM, тап 56 → защёлка 60 (множитель 1/2)
        player = start_loop(args.click_a)
        probe.mark_phase("A", started)
        probe.run_phase(
            args.seconds_a,
            label="A (клик 120 + тап 56 → ждём защёлку 60, множитель 1/2)",
            tap_bpm=args.tap_bpm,
            taps=args.taps,
            started=started,
        )
        state_a = probe.latch_state()
        probe.save_frame(os.path.join(args.png_dir, "tap-octave-a.png"))

        # фаза B: трек 90 БЕЗ тапа → сетка держит защёлку, детекция OFF_GRID
        stop_loop(player)
        player = start_loop(args.click_b)
        probe.mark_phase("B", started)
        probe.run_phase(
            args.seconds_b,
            label="B (клик 90 без тапа → держим защёлку)",
            started=started,
        )
        state_b = probe.latch_state()
        probe.save_frame(os.path.join(args.png_dir, "tap-octave-b.png"))

        # фаза C: тап 90 → пере-защёлка, сетка идёт на 90
        probe.mark_phase("C", started)
        probe.run_phase(
            args.seconds_c,
            label="C (тап 90 → пере-защёлка, сетка 90)",
            tap_bpm=args.tap_bpm_b,
            taps=args.taps,
            started=started,
        )
        state_c = probe.latch_state()
        probe.save_frame(os.path.join(args.png_dir, "tap-octave-c.png"))
    finally:
        stop_loop(player)
        probe.timeline.stop()
        probe.audio.stop()
        for _ in range(50):
            QCoreApplication.processEvents()
            time.sleep(0.001)

    print("=== фазы (начало, с) ===")
    for name, moment in probe.phase_times:
        print(f"  {name}: t+{moment:.2f}")
    print("=== тапы ===")
    for moment, bpm in probe.taps:
        print(
            f"t+{moment - started:6.2f} с: bpm={bpm if bpm is None else round(bpm, 2)}"
        )
    print("=== периоды сетки по секундам (t, период мс, bpm, защёлка) ===")
    for row in probe.period_rows:
        print(
            f"{row[0]:6.1f} с: {row[1]:7.1f} мс  {row[2]:7.2f} BPM  latch={row[3]:6.2f}"
        )
    for name, state in (("A", state_a), ("B", state_b), ("C", state_c)):
        print(f"=== состояние после фазы {name} ===")
        for key, value in state.items():
            print(f"  {key}: {value}")
        print(f"  вердикты за фазу: {dict(probe.phase_verdicts(name))}")
        print(f"  доехало до виджета: {dict(probe.phase_widget_verdicts(name))}")
        print(f"  карта вердиктов виджета: {dict(probe.widget_map_verdicts())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
