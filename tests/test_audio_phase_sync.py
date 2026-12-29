"""Phase-режим таймлайна: биты эмитятся по сетке BeatClock.

Проверяется три вещи:

- в `audio_sync: "phase"` сетка таймлайна садится на измеренные биты аудио
  (ошибка эмиссии против измеренных меток, а не против тик-цикла), а паттерн
  продвигается, потому что бит выдаёт клок, а не счётчик тиков;
- в `audio_sync: "off"` поведение прежнее: биты по таймеру, BPM из конфига,
  `Beat.t_ns` пуст;
- `audio_sync` объявлен в схеме, неизвестное значение падает с путём до поля,
  а `follow_bpm` читается как `tempo`.

Синтез в e2e переводится в paced-режим: без него `SynthAudioSource` генерирует
~3000 чанков/с и метки времени нефизичны.
"""

import math
import statistics
import time
from fractions import Fraction

import pytest
from marshmallow import ValidationError

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

from app.lib.config.component.beats_stream.timeline.schema import (
    TimelineComponentConfigSchema,
)
from app.lib.config.config import Config
from app.lib.dto.component.audio_stream.beat_timing import BeatTiming
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.phase_feedback import PhaseVerdict
from app.lib.host import Host
from tests.support.config_builder import make_args, write_config

pytest.importorskip("aubio")

TIMELINE_BPM = 100.0
SYNTH_BPM = 120.0
MUSIC_PERIOD_MS = 60_000.0 / SYNTH_BPM


def _components(audio_sync: str) -> list[dict]:
    return [
        {
            "type": "audio_stream",
            "name": "main-audio-stream",
            "source": "synth",
            "synth_bpm": SYNTH_BPM,
        },
        {
            "type": "beats_stream_timeline",
            "name": "main-beats-stream",
            "bpm": TIMELINE_BPM,
            "patterns": {"pattern-1": [1, 1, 1, 1]},
            "flow": ["pattern-1"],
            "hooks": {},
            "audio_sync": audio_sync,
        },
        {"type": "monitor_logger", "name": "beat-stream-monitor"},
        {"type": "monitor_logger", "name": "timeline-beat-monitor"},
    ]


def _connections() -> list[dict]:
    return [
        {
            "protocols": ["beats_stream"],
            "sources": ["main-audio-stream"],
            "targets": ["beat-stream-monitor"],
        },
        {
            "protocols": ["beats_stream"],
            "sources": ["main-beats-stream"],
            "targets": ["timeline-beat-monitor"],
        },
        {
            "protocols": ["audio_clock"],
            "sources": ["main-audio-stream"],
            "targets": ["main-beats-stream"],
        },
    ]


@pytest.fixture
def paced_synth(monkeypatch):
    """Синтез в реальном времени: без пейсинга метки битов нефизичны."""
    from app.lib.component.audio_stream import component as audio_component
    from app.lib.component.audio_stream.audio_source import SynthAudioSource

    def paced(*, bpm):
        return SynthAudioSource(bpm=bpm, paced=True)

    monkeypatch.setattr(audio_component, "SynthAudioSource", paced)


def _host(tmp_path, qapp, audio_sync: str) -> Host:
    cfg_path = write_config(tmp_path, _components(audio_sync), _connections())
    host = Host(config=Config(make_args(cfg_path)), app=qapp)
    host.run()
    return host


def _spin(seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.001)


def _link_control(qapp, timeline) -> None:
    """Слинковать control-канал вручную: его источник в бою — UI, не монитор.

    `status` таймлайна эмитится в `beats_stream_control`, а в Host-конфиге
    без `ui_main` линка этого протокола нет — `send` упал бы
    `ExceptionChannelNotReady` на первом же `start()`.
    """
    from app.lib.channel.beats_stream_control import BeatsStreamControlChannel
    from app.lib.channel.connection_role import ConnectionRole

    control = BeatsStreamControlChannel(parent=qapp, objectName="control-link")
    timeline.connect_channel(role=ConnectionRole.TARGET, channel=control)
    control.mark_linking_complete()


def _wrapped_error_ms(t_ns: int, reference: list[int], period_ns: float) -> float:
    """Кратчайшее расстояние от метки до ближайшей точки эталона, мс."""
    nearest = min(reference, key=lambda value: abs(value - t_ns))
    delta = float(t_ns - nearest)
    delta -= period_ns * math.floor(delta / period_ns + 0.5)
    return delta / 1e6


def test_phase_feedback_travels_to_beats_stream(tmp_path, qapp):
    """Вердикт петли доезжает до потребителя `beats_stream` вместе с ошибкой.

    Без звука: измеренные биты подаются прямо в слот `audio_clock`, а вердикт
    читается на стороне приёмника линка (маркер в UI красится именно им).
    """
    host = _host(tmp_path, qapp, "phase")
    timeline = host.components.get_by_name("main-beats-stream")
    monitor = host.components.get_by_name("timeline-beat-monitor")
    _link_control(qapp, timeline)
    received = []
    monitor.beats_stream_channel.signal_phase_feedback.connect(received.append)

    def feed(t_ns: int) -> None:
        timeline.on_signal_audio_beat(
            BeatTiming(t_beat_ns=t_ns, bpm=TIMELINE_BPM, accent=0.5)
        )

    t0 = time.monotonic_ns()
    feed(t0)  # первый лок: сетка ставится на этот бит
    period_ns = int(round(timeline.beat_clock.period_ns))
    feed(t0 + period_ns)  # ровно в точку сетки
    feed(t0 + 2 * period_ns + int(period_ns * 0.4))  # 0.4 периода — отказ

    assert len(received) == 3, f"вердиктов пришло {len(received)}"
    assert [item.t_ns for item in received] == [
        t0,
        t0 + period_ns,
        t0 + 2 * period_ns + int(period_ns * 0.4),
    ]
    assert [item.verdict for item in received] == [
        PhaseVerdict.ACCEPTED,
        PhaseVerdict.ACCEPTED,
        PhaseVerdict.REJECTED,
    ]
    # ошибка приходит со знаком (измеренное минус ближайшая точка сетки)
    assert received[2].error_ns > 0
    assert abs(received[2].error_ns) >= timeline.beat_clock.period_ns / 3
    assert received[2].step_ns == 0


def test_phase_mode_emits_beats_on_measured_grid(tmp_path, qapp, paced_synth):
    """Phase: сетка битов таймлайна садится на измеренные биты аудио."""
    host = _host(tmp_path, qapp, "phase")
    audio = host.components.get_by_name("main-audio-stream")
    timeline = host.components.get_by_name("main-beats-stream")
    monitor = host.components.get_by_name("timeline-beat-monitor")

    assert timeline.audio_sync == "phase"
    _link_control(qapp, timeline)

    measured: list[BeatTiming] = []
    emitted: list[tuple[int, Beat]] = []
    timeline.audio_clock_channel.signal_beat.connect(measured.append)
    monitor.beats_stream_channel.signal_beat.connect(
        lambda beat: emitted.append((time.monotonic_ns(), beat))
    )

    audio.start()
    timeline.start()
    locked = False
    try:
        deadline = time.monotonic() + 12
        while len(emitted) < 12 and time.monotonic() < deadline:
            QCoreApplication.processEvents()
            if timeline.beat_clock.locked:
                locked = True
            time.sleep(0.001)
    finally:
        timeline.stop()
        audio.stop()

    assert len(measured) >= 4, f"аудио дало всего {len(measured)} битов"
    # лок проверяем во время прогона: после stop() возраст последнего бита
    # быстро превышает drop_out_after, и locked корректно становится False
    assert locked, "фазовая петля не залочилась"
    assert len(emitted) >= 6, f"таймлайн эмитил всего {len(emitted)} битов"
    assert all(isinstance(beat, Beat) for _, beat in emitted)
    # бит по сетке клока несёт плановую метку точки сетки, а не время таймера
    assert all(beat.t_ns is not None for _, beat in emitted)

    period_ns = timeline.beat_clock.period_ns
    # после сходимости (8 битов, см. план) и не раньше 4-го измеренного бита
    reference = [timing.t_beat_ns for timing in measured]
    floor_ns = reference[min(3, len(reference) - 1)]
    marks = [beat.t_ns for _, beat in emitted if beat.t_ns is not None]
    steady = [mark for mark in marks if mark >= floor_ns]
    assert len(steady) >= 3, f"после лока эмитировано всего {len(steady)} битов"
    errors = [abs(_wrapped_error_ms(mark, reference, period_ns)) for mark in steady]
    assert statistics.median(errors) <= 10.0, (
        f"медиана |t_emit − t_beat| {statistics.median(errors):.1f} мс > 10: "
        f"{[round(value, 1) for value in errors]}"
    )
    assert max(errors) <= 25.0, (
        f"максимум |t_emit − t_beat| {max(errors):.1f} мс > 25: "
        f"{[round(value, 1) for value in errors]}"
    )

    # двойных битов нет: соседние эмиссии не ближе полупериода
    gaps = [later - earlier for earlier, later in zip(marks, marks[1:], strict=False)]
    assert min(gaps) > period_ns / 2, f"двойные биты: зазоры {gaps} против {period_ns}"

    # lookahead: у каждого бита есть следующая точка сетки (потребитель
    # готовит переход к N+1). До лока шаг считается от базового 100 BPM
    # (600 мс), после — от измеренного периода
    lookaheads = [
        (beat.t_ns, beat.next_ns - beat.t_ns)
        for _, beat in emitted
        if beat.next_ns is not None and beat.t_ns is not None
    ]
    assert len(lookaheads) == len(emitted), "бит без next_ns в phase-режиме"
    steady_spans = [span for t_ns, span in lookaheads if t_ns >= floor_ns]
    assert steady_spans, "после лока нет битов с next_ns"
    assert all(
        abs(span - period_ns) <= period_ns * 0.1 for span in steady_spans
    ), f"next_ns не на измеренный период впереди: {steady_spans} / {period_ns}"
    assert all(span > 0 for _, span in lookaheads), "next_ns не впереди t_ns"

    # паттерн продвигается: бит выдаёт клок, тик-счётчик в phase не ведётся
    parts = [beat.pattern_part.value for _, beat in emitted]
    assert len(set(parts)) >= 3, f"паттерн стоит на месте: {parts}"

    # темп таймлайна — измеренный, а не конфигный
    assert timeline.bpm.value == pytest.approx(SYNTH_BPM, abs=2.0), (
        f"bpm таймлайна {timeline.bpm.value:.2f} не следует за музыкой " f"{SYNTH_BPM}"
    )


def test_off_mode_keeps_timer_grid(tmp_path, qapp, paced_synth):
    """Регрессия: тот же конфиг в `audio_sync: "off"` — прежний тик-цикл."""
    host = _host(tmp_path, qapp, "off")
    timeline = host.components.get_by_name("main-beats-stream")
    monitor = host.components.get_by_name("timeline-beat-monitor")

    assert timeline.audio_sync == "off"
    assert not timeline.phase_sync
    _link_control(qapp, timeline)

    emitted: list[tuple[int, Beat]] = []
    monitor.beats_stream_channel.signal_beat.connect(
        lambda beat: emitted.append((time.monotonic_ns(), beat))
    )

    timeline.start()
    _spin(1.6)
    timeline.stop()

    assert len(emitted) >= 2, f"таймлайн эмитил всего {len(emitted)} битов"
    beats = [beat for _, beat in emitted]
    # off: метка сетки не ставится, момент бита — момент эмиссии; будущего
    # режим не знает — срока следующей точки тоже нет
    assert all(beat.t_ns is None for beat in beats)
    assert all(beat.next_ns is None for beat in beats)
    # темп из конфига, таймер бита — 600 мс при 100 BPM
    assert timeline.bpm.value == pytest.approx(TIMELINE_BPM)
    stamps = [stamp for stamp, _ in emitted]
    gaps_ms = [
        (later - earlier) / 1e6
        for earlier, later in zip(stamps, stamps[1:], strict=False)
    ]
    assert all(abs(gap - 600.0) <= 90.0 for gap in gaps_ms), (
        f"интервалы битов {[round(gap, 1) for gap in gaps_ms]} не похожи на "
        f"{TIMELINE_BPM} BPM"
    )


def test_phase_pause_resume_keeps_grid(qapp):
    """Пауза в phase: сетка замораживается, возобновление без догона пачкой."""
    from app.lib.channel.beats_stream import BeatsStreamChannel
    from app.lib.channel.connection_role import ConnectionRole
    from app.lib.component.beats_stream.timeline.component import (
        TimelineBeatsStreamComponent,
    )
    from app.lib.dto.component.beats_stream.timeline.config import (
        PatternConfig,
        TimelineBeatsStreamComponentConfig,
    )

    component = TimelineBeatsStreamComponent(
        parent=qapp,
        component_config=TimelineBeatsStreamComponentConfig(
            name="tl",
            type="beats_stream_timeline",  # type: ignore[arg-type]
            bpm=SYNTH_BPM,
            patterns={"p1": PatternConfig(name="p1", structure=[1, 1, 1, 1])},
            flow=["p1"],
            hooks={},
            audio_sync="phase",
        ),
    )
    link = BeatsStreamChannel(parent=qapp, objectName="link")
    component.connect_channel(role=ConnectionRole.SOURCE, channel=link)
    link.mark_linking_complete()
    _link_control(qapp, component)

    from app.lib.dto.connection.envelope import unwrap

    emitted: list[tuple[int, Beat]] = []
    # канал-линк отдаёт конверт: разворачиваем, как слот компонента
    link.signal_beat.connect(
        lambda payload: emitted.append((time.monotonic_ns(), unwrap(payload)))
    )

    component.start()
    _spin(1.1)
    component.stop()
    paused_count = len(emitted)
    _spin(0.6)  # пауза: таймер погашен, битов быть не должно
    after_pause_count = len(emitted)
    component.start()
    _spin(0.7)
    component.stop()

    assert paused_count >= 2, f"до паузы эмитировано всего {paused_count} битов"
    # на паузе битов не было: сетка заморожена, а не свободный ход
    assert (
        after_pause_count == paused_count
    ), f"на паузе эмитировано {after_pause_count - paused_count} битов"
    # догона пачкой нет: после возобновления не больше двух битов за 0.7 с
    assert (
        len(emitted) - paused_count <= 2
    ), f"после паузы лавина: {len(emitted) - paused_count} битов за 0.7 с"
    # фаза сохранена: все точки сетки лежат на одной решётке периода
    period_ns = component.beat_clock.period_ns
    marks = [beat.t_ns for _, beat in emitted if beat.t_ns is not None]
    assert len(marks) >= paused_count + 1
    offsets = [int((mark - marks[0]) % period_ns) for mark in marks[1:]]
    assert all(
        min(offset, int(period_ns) - offset) < 1_000_000 for offset in offsets
    ), f"сетка сдвинулась после паузы: смещения от решётки {offsets} нс"


def _base_config(**overrides) -> dict:
    config = {
        "name": "main-beats-stream",
        "type": "beats_stream_timeline",
        "bpm": TIMELINE_BPM,
        "patterns": {"pattern-1": [1, 1, 1, 1]},
        "flow": ["pattern-1"],
        "hooks": {},
    }
    config.update(overrides)
    return config


def _timeline():
    from app.lib.component.beats_stream.timeline.beats_per_minute import (
        BeatsPerMinute,
    )
    from app.lib.component.beats_stream.timeline.pattern import Pattern
    from app.lib.component.beats_stream.timeline.timeline import Timeline

    flow = [
        Pattern(id="p1", name="a", structure=[1, 1]),
        Pattern(id="p2", name="b", structure=[1]),
    ]
    return Timeline(flow=flow, bpm=BeatsPerMinute(value=60.0, ticks_in_beat=2))


def test_advance_beat_emits_and_wraps_without_ticks():
    """advance_beat выдаёт бит и продвигает паттерн, тик-счётчик не трогает."""
    timeline = _timeline()
    beats = [timeline.advance_beat() for _ in range(3)]
    assert [beat.pattern_id for beat in beats] == ["p1", "p1", "p2"]
    # прогресс в phase ведёт клок: пока он не задан, тик-счётчик остаётся 0
    assert timeline.beat_progress == 0.0


def test_clock_progress_drives_progress_properties():
    """Прогресс бита и паттерна в phase считается от клока, не от тиков."""
    timeline = _timeline()
    timeline.advance_beat()
    timeline.set_clock_progress(0.5)
    assert timeline.beat_progress == 0.5
    assert timeline.pattern_progress == 0.5 / 2
    timeline.advance_beat()
    assert timeline.pattern_progress == 1.5 / 2
    # None — возврат к тик-формуле (off/tempo)
    timeline.set_clock_progress(None)
    assert timeline.beat_progress == 0.0


def test_step_beat_back_returns_to_emitted_beat():
    """PREV_BEAT в phase: шаг паттерна назад на границе и внутри паттерна."""
    timeline = _timeline()
    timeline.advance_beat()
    emitted = timeline.advance_beat()
    timeline.step_beat_back()
    assert timeline.advance_beat().pattern_part == emitted.pattern_part

    fresh = _timeline()
    fresh.step_beat_back()
    assert fresh.advance_beat().pattern_id == "p2"


def test_schema_audio_sync_and_sync_offset():
    """Схема: `audio_sync` и `sync_offset_ms` с дефолтами и валидацией."""
    schema = TimelineComponentConfigSchema()
    defaults = schema.load(_base_config())
    assert defaults.audio_sync == "off"
    assert defaults.sync_offset_ms == 0.0

    loaded = schema.load(_base_config(audio_sync="phase", sync_offset_ms=5.0))
    assert loaded.audio_sync == "phase"
    assert loaded.sync_offset_ms == 5.0

    with pytest.raises(ValidationError) as error:
        schema.load(_base_config(audio_sync="wild"))
    assert "audio_sync" in str(error.value)


def test_follow_bpm_reads_as_tempo(qapp):
    """`follow_bpm=true` — синоним `audio_sync="tempo"`, не `phase`."""
    from app.lib.component.beats_stream.timeline.component import (
        TimelineBeatsStreamComponent,
    )
    from app.lib.dto.component.beats_stream.timeline.config import (
        PatternConfig,
        TimelineBeatsStreamComponentConfig,
    )

    component = TimelineBeatsStreamComponent(
        parent=qapp,
        component_config=TimelineBeatsStreamComponentConfig(
            name="tl",
            type="beats_stream_timeline",  # type: ignore[arg-type]
            bpm=TIMELINE_BPM,
            patterns={"p1": PatternConfig(name="p1", structure=[1])},
            flow=["p1"],
            hooks={},
            follow_bpm=True,
        ),
    )
    assert component.audio_sync == "tempo"
    assert not component.phase_sync


# --- порядок темпа по тапу: ориентир, устаканивание, применение ---

MEASURED_BPM = 126.0
TAP_BPM = 56.0


def _feed_measured(
    component,
    bpm: float,
    count: int,
    *,
    start_ns: int | None = None,
    verdicts: list | None = None,
) -> list[int]:
    """Ровные измеренные биты в слот `audio_clock`, как от детектора.

    Метки растут ровно на период `bpm` — так проверяется и устаканивание
    (окно 3 с), и то, что сетка не двигается вслед за чужой октавой.
    """
    period_ns = int(round(60_000_000_000 / bpm))
    t0 = time.monotonic_ns() if start_ns is None else start_ns
    times = []
    for index in range(count):
        t_ns = t0 + index * period_ns
        component.on_signal_audio_beat(BeatTiming(t_beat_ns=t_ns, bpm=bpm, accent=0.5))
        times.append(t_ns)
        if verdicts is not None:
            verdicts.append(component.beat_clock.last_verdict)
    return times


def _tap_component(qapp, *, audio_sync: str = "phase", bpm: float = 60.0):
    """Таймлайн с расширенным диапазоном: тап 56 не должен клампиться."""
    return _standalone_timeline(qapp, audio_sync=audio_sync, bpm=bpm, bpm_min=50.0, bpm_max=200.0)


def test_tap_latches_level_and_grid_follows_it(qapp):
    """Тап 56 при детекции 126: после устаканивания сетка идёт на 63 BPM."""
    component, _ = _tap_component(qapp)
    try:
        component.set_bpm(TAP_BPM)
        _feed_measured(component, MEASURED_BPM, 12)

        clock = component.beat_clock
        assert component._latch is not None
        assert component._latch.latched
        assert component._latch.factor == Fraction(1, 2)
        assert clock.latched
        assert clock.latched_bpm == pytest.approx(63.0, abs=0.5)
        # период сетки 952 мс: уровень берётся у тапа, период — у детектора
        assert clock.period_ns == pytest.approx(952.4e6, abs=10e6)
        assert component.bpm.value == pytest.approx(63.0, abs=0.5)
        # ориентир тапа в UI остаётся заданным, а не защёлкнутым
        assert component.base_bpm == pytest.approx(TAP_BPM)
    finally:
        component.stop()


def test_tap_at_detected_tempo_keeps_level(qapp):
    """Тап 126 при той же детекции — множитель 1, сетка остаётся 126."""
    component, _ = _tap_component(qapp)
    try:
        component.set_bpm(MEASURED_BPM)
        _feed_measured(component, MEASURED_BPM, 12)

        clock = component.beat_clock
        assert clock.latched
        assert component._latch.factor == Fraction(1)
        assert clock.latched_bpm == pytest.approx(126.0, abs=0.5)
        assert clock.bpm == pytest.approx(126.0, abs=0.5)
    finally:
        component.stop()


def test_repeated_tap_relatches_without_moving_level(qapp):
    """Повторный тап 56 пере-защёлкивает тот же уровень без переезда сетки."""
    component, _ = _tap_component(qapp)
    try:
        component.set_bpm(TAP_BPM)
        times = _feed_measured(component, MEASURED_BPM, 12)
        clock = component.beat_clock
        latched_period_ns = clock.period_ns
        assert clock.latched

        component.set_bpm(TAP_BPM)
        # новый тап снимает защёлку: окно устаканивания начинается заново
        assert not clock.latched
        _feed_measured(component, MEASURED_BPM, 12, start_ns=times[-1])

        assert clock.latched
        assert clock.period_ns == pytest.approx(latched_period_ns)
        assert clock.latched_bpm == pytest.approx(63.0, abs=0.5)
    finally:
        component.stop()


def test_latched_level_survives_octave_change_of_detection(qapp):
    """После защёлки детекция ушла на 180 — сетка держит 63 и не перелочивается."""
    component, _ = _tap_component(qapp)
    try:
        component.set_bpm(TAP_BPM)
        times = _feed_measured(component, MEASURED_BPM, 12)
        clock = component.beat_clock
        assert clock.latched

        verdicts: list = []
        _feed_measured(component, 180.0, 12, start_ns=times[-1], verdicts=verdicts)

        assert PhaseVerdict.RELOCKED not in verdicts
        assert clock.latched_bpm == pytest.approx(63.0, abs=0.5)
        # период может гулять ВНУТРИ полосы (лёгкий дрейф), но не на 180
        low, high = 63.0 * 0.9, 63.0 * 1.1
        assert low <= clock.bpm <= high
    finally:
        component.stop()


def test_tempo_band_holds_measured_bpm_after_tap(qapp):
    """Tempo: после тапа 90 октава детекции 180 зажимается полосой ±10 %."""
    component, received = _tap_component(qapp, audio_sync="tempo", bpm=90.0)
    try:
        component.set_bpm(90.0)
        times = _feed_measured(component, 180.0, 12)

        assert component._latch is not None
        assert component._latch.latched
        # уровень 90 защёлкнут (180 × 1/2), применённый темп — край полосы
        assert component._latch.latched_bpm == pytest.approx(90.0, abs=0.5)
        assert component.bpm.value == pytest.approx(99.0, abs=0.5)
        assert received["bpm_updated"][-1] == pytest.approx(99.0, abs=0.5)

        # медленная детекция тоже не выходит за полосу: низ 90 − 10 %
        _feed_measured(component, 60.0, 4, start_ns=times[-1])
        assert component.bpm.value == pytest.approx(81.0, abs=0.5)
    finally:
        component.stop()


def test_tempo_without_tap_ignores_band(qapp):
    """Без тапа в сессии tempo-режим прежний: измерение главнее."""
    component, _ = _tap_component(qapp, audio_sync="tempo", bpm=90.0)
    try:
        assert component._latch is None
        _feed_measured(component, 180.0, 12)
        assert component.bpm.value == pytest.approx(180.0, abs=0.5)
        assert component._latch is None
    finally:
        component.stop()



def test_phase_mode_without_sync_offset_loads():
    """Схема: `phase` без `sync_offset_ms` грузится, дефолт 0."""
    schema = TimelineComponentConfigSchema()
    loaded = schema.load(_base_config(audio_sync="phase"))
    assert loaded.audio_sync == "phase"
    assert loaded.sync_offset_ms == 0.0


def test_schema_sync_offset_rejects_non_number():
    """Схема: нечисловой `sync_offset_ms` падает с путём до поля."""
    schema = TimelineComponentConfigSchema()
    with pytest.raises(ValidationError) as error:
        schema.load(_base_config(sync_offset_ms="five"))
    assert "sync_offset_ms" in str(error.value)


def _standalone_timeline(
    qapp,
    *,
    audio_sync: str = "off",
    bpm: float = TIMELINE_BPM,
    bpm_min: float = 90.0,
    bpm_max: float = 150.0,
    follow_bpm: bool = False,
):
    """Таймлайн без Host: свой канал битов и control-линк для сигналов в UI."""
    from app.lib.channel.beats_stream import BeatsStreamChannel
    from app.lib.channel.beats_stream_control import BeatsStreamControlChannel
    from app.lib.channel.connection_role import ConnectionRole
    from app.lib.component.beats_stream.timeline.component import (
        TimelineBeatsStreamComponent,
    )
    from app.lib.dto.component.beats_stream.timeline.config import (
        PatternConfig,
        TimelineBeatsStreamComponentConfig,
    )
    from app.lib.dto.connection.envelope import unwrap

    component = TimelineBeatsStreamComponent(
        parent=qapp,
        component_config=TimelineBeatsStreamComponentConfig(
            name="tl",
            type="beats_stream_timeline",  # type: ignore[arg-type]
            bpm=bpm,
            bpm_min=bpm_min,
            bpm_max=bpm_max,
            audio_sync=audio_sync,
            follow_bpm=follow_bpm,
            patterns={"p1": PatternConfig(name="p1", structure=[1, 1, 1, 1])},
            flow=["p1"],
            hooks={},
        ),
    )
    beats_link = BeatsStreamChannel(parent=qapp, objectName="link")
    component.connect_channel(role=ConnectionRole.SOURCE, channel=beats_link)
    beats_link.mark_linking_complete()
    # приёмник control — как UI в бою; слоты получают развёрнутый payload
    control = BeatsStreamControlChannel(parent=qapp, objectName="control-link")
    component.connect_channel(role=ConnectionRole.TARGET, channel=control)
    control.mark_linking_complete()
    received: dict[str, list[float]] = {"bpm_updated": [], "bpm_measured": []}
    control.signal_bpm_updated.connect(
        lambda payload: received["bpm_updated"].append(unwrap(payload))
    )
    control.signal_bpm_measured.connect(
        lambda payload: received["bpm_measured"].append(unwrap(payload))
    )
    return component, received


def test_phase_bpm_measured_goes_on_own_signal(qapp):
    """Phase: измеренный темп едет `bpm_measured`, а не `bpm_updated`."""
    component, received = _standalone_timeline(qapp, audio_sync="phase")
    try:
        component.start()
        # база для UI — заданный темп; измеренный придёт своим сигналом
        assert received["bpm_updated"] == [TIMELINE_BPM]
        assert received["bpm_measured"] == []

        component._apply_measured_bpm(SYNTH_BPM)
        assert received["bpm_measured"] == [SYNTH_BPM]
        assert received["bpm_updated"] == [TIMELINE_BPM]
        assert component.bpm.value == pytest.approx(SYNTH_BPM)
        assert component.base_bpm == pytest.approx(TIMELINE_BPM)
    finally:
        component.stop()


def test_phase_bpm_measured_is_throttled(qapp):
    """Phase: сигнал не чаще раза в секунду и только при изменении >0.3 BPM."""
    component, received = _standalone_timeline(qapp, audio_sync="phase")
    try:
        component.start()
        component._apply_measured_bpm(SYNTH_BPM)
        # мелочь меньше порога — не пересылаем
        component._apply_measured_bpm(SYNTH_BPM + 0.2)
        assert received["bpm_measured"] == [SYNTH_BPM]
        # заметное изменение, но раньше секунды — тоже нет
        component._apply_measured_bpm(SYNTH_BPM + 4.0)
        assert received["bpm_measured"] == [SYNTH_BPM]
        assert component.bpm.value == pytest.approx(SYNTH_BPM + 4.0)
        # через секунду тот же темп наконец доезжает
        time.sleep(1.05)
        component._apply_measured_bpm(SYNTH_BPM + 4.0)
        assert received["bpm_measured"] == [SYNTH_BPM, SYNTH_BPM + 4.0]
    finally:
        component.stop()


def test_tempo_applies_measured_bpm_with_clamp(qapp):
    """Tempo: измеренный BPM применяется с клэмпом `bpm_min..bpm_max`, фаз нет."""
    component, received = _standalone_timeline(qapp, audio_sync="tempo")
    try:
        component.on_signal_audio_beat(BeatTiming(t_beat_ns=0, bpm=300.0, accent=0.5))
        assert component.bpm.value == pytest.approx(component.component_config.bpm_max)
        assert received["bpm_updated"] == [component.component_config.bpm_max]

        # изменение меньше 0.3 BPM — тик-цикл не перезапускается
        component.on_signal_audio_beat(BeatTiming(t_beat_ns=0, bpm=149.9, accent=0.5))
        assert received["bpm_updated"] == [component.component_config.bpm_max]

        component.on_signal_audio_beat(BeatTiming(t_beat_ns=0, bpm=30.0, accent=0.5))
        assert component.bpm.value == pytest.approx(component.component_config.bpm_min)
        assert received["bpm_updated"][-1] == component.component_config.bpm_min
        # в tempo измеренный — это и есть темп: отдельного сигнала нет
        assert received["bpm_measured"] == []
    finally:
        component.stop()


def test_off_mode_ignores_measurements(qapp):
    """Off: измеренные биты копятся, темп не меняется, сигналов нет."""
    component, received = _standalone_timeline(qapp, audio_sync="off")
    try:
        component.on_signal_audio_beat(BeatTiming(t_beat_ns=0, bpm=137.0, accent=0.5))
        assert component.bpm.value == pytest.approx(TIMELINE_BPM)
        assert received == {"bpm_updated": [], "bpm_measured": []}
        assert component.last_audio_beat is not None
    finally:
        component.stop()

