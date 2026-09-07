from app.lib.component.beats_stream.timeline.beats_per_minute import BeatsPerMinute
from app.lib.component.beats_stream.timeline.pattern import Pattern
from app.lib.component.beats_stream.timeline.timeline import Timeline


def _patterns():
    return [Pattern(id="p1", name="a", structure=[1, 1]), Pattern(id="p2", name="b", structure=[1])]


def _bpm():
    return BeatsPerMinute(value=60.0, ticks_in_beat=2)


def _timeline():
    return Timeline(flow=_patterns(), bpm=_bpm())


def test_tick_at_zero_emits_beat():
    tl = _timeline()
    beat = tl.tick()
    assert beat is not None
    assert beat.pattern_id == "p1"


def test_tick_after_ticks_in_beat_resets():
    tl = _timeline()
    tl.tick()
    assert tl.beat_progress == 1 / 2


def test_get_beat_wraps_to_next_pattern():
    tl = _timeline()
    # первый паттерн (структура [1,1]) даёт 2 бита, затем wrap
    tl.get_beat()
    tl.get_beat()
    beat = tl.get_beat()
    assert beat.pattern_id == "p2"


def test_reset_beat_progress():
    tl = _timeline()
    tl.reset_beat_progress()
    assert tl.beat_progress == 0.0


def test_set_next_pattern_cycles_back():
    tl = _timeline()
    tl.set_next_pattern_as_current()
    tl.set_next_pattern_as_current()
    assert tl.current_pattern.id == "p1"


def test_pattern_progress_formula():
    tl = _timeline()
    # ticks_count=0, current_pattern_beat_index=0, length первого паттерна=2
    assert tl.pattern_progress == 0.0
