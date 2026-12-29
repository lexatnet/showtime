"""Time-based тик TimelineBeatsStreamComponent: компенсация дрейфа.

Биты считаются от монотонного времени (QElapsedTimer + TickScheduler),
а не от числа срабатываний таймера: систематическое опоздание
обработки не накапливается в дрейфе битов.
"""

import time

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication, QTimer

from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.component.beats_stream.timeline.component import (
    TimelineBeatsStreamComponent,
)
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)


def _make_component(qapp, bpm: float = 600.0):  # 10 тиков в секунду
    component = TimelineBeatsStreamComponent(
        parent=qapp,
        component_config=TimelineBeatsStreamComponentConfig(
            name="bs",
            type="beats_stream_timeline",  # type: ignore[arg-type]
            bpm=bpm,
            patterns={"p1": PatternConfig(name="p1", structure=[1, 1, 1, 1])},
            flow=["p1"],
            hooks={},
        ),
    )
    # канал готов к отправке после линковки — эмулируем связку с линком
    link = BeatsStreamChannel(parent=qapp, objectName="link")
    component.connect_channel(role=ConnectionRole.SOURCE, channel=link)
    link.mark_linking_complete()
    # control-канал тоже должен быть слинкован (status setter шлёт по нему)
    from app.lib.channel.beats_stream_control import BeatsStreamControlChannel

    control_link = BeatsStreamControlChannel(parent=qapp, objectName="control-link")
    component.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    control_link.mark_linking_complete()
    beats: list[float] = []
    link.signal_beat.connect(lambda beat: beats.append(time.monotonic()))
    return component, beats


def _spin(qapp, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.005)


@pytest.mark.flaky  # тайминговый: изредка падает сам по себе (сетка тиков)
def test_beats_stay_on_grid_despite_slow_tick(qapp):
    """Обработка, систематически опаздывающая на ~30% интервала, не дрейфует.

    600 BPM = тик каждые 100 мс. QTimer срабатывает каждые 130 мс
    (эмулируем задержкой в tick), но биты привязаны к монотонной сетке.

    Порог самонормирующийся: число битов сравнивается не с константой
    wall-clock (зависит от загрузки машины), а с фактической
    длительностью между первым и последним битом. С компенсацией —
    ~1 бит на 100 мс реальной длительности; чистый дрейф дал бы
    100/130 ≈ 0.77. Порог 0.85 разделяет их с запасом.
    """
    component, beats = _make_component(qapp)
    original_tick = component.tick

    def slow_tick() -> None:
        time.sleep(0.030)  # имитация latency обработки
        original_tick()

    component.timer.timeout.disconnect(component.tick)
    component.timer.timeout.connect(slow_tick)

    component.start()
    _spin(qapp, 2.5)
    component.stop()

    duration = beats[-1] - beats[0]
    expected = duration / 0.1
    assert len(beats) >= 0.85 * expected, (
        f"drift suspected: {len(beats)} beats over {duration:.2f}s "
        f"({len(beats) / expected:.2f} of grid rate)"
    )


def test_start_twice_reanchors(qapp):
    """Повторный start (например, после RESET_BEAT) переустанавливает якорь
    и не порождает лавину отставших тиков."""
    component, beats = _make_component(qapp)
    component.start()
    _spin(qapp, 0.4)
    count_before = len(beats)
    component.start()  # re-anchor: тик немедленно, дальше — по новой сетке
    _spin(qapp, 0.1)
    # за 0.1 с при 100 мс интервале — не больше пары битов (без лавины)
    assert len(beats) - count_before <= 2
    component.stop()


def test_set_bpm_changes_rate(qapp):
    """Смена BPM переустанавливает якорь и меняет частоту битов."""
    component, beats = _make_component(qapp, bpm=600.0)  # 100 мс
    component.start()
    _spin(qapp, 0.35)
    count_slow = len(beats)
    component.set_bpm(1200.0)  # 50 мс
    _spin(qapp, 0.5)
    component.stop()
    count_fast = len(beats) - count_slow
    # на 50 мс за 0.5 с — ~10 битов; допуск на шедулинг тестового цикла
    assert count_fast >= 7, f"expected ~10 beats at 1200bpm, got {count_fast}"
