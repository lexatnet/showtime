from app.lib.component.beats_stream.timeline.beats_per_minute import BeatsPerMinute


def test_tick_delta_120bpm_1tick_is_500ms():
    bpm = BeatsPerMinute(value=120.0, ticks_in_beat=1)
    assert bpm.tick_delta.milliseconds == 500


def test_next_beat_threshold():
    bpm = BeatsPerMinute(value=120.0, ticks_in_beat=4)
    assert bpm.next_beat(3) is False
    assert bpm.next_beat(4) is True
    assert bpm.next_beat(5) is True


def test_float_conversion():
    bpm = BeatsPerMinute(value=90.0, ticks_in_beat=1)
    assert float(bpm) == 90.0
