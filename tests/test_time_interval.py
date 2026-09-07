from datetime import timedelta

from app.lib.time_interval import TimeInterval


def test_from_milliseconds():
    ti = TimeInterval.from_milliseconds(500)
    assert ti.milliseconds == 500
    assert ti.seconds == 0.5


def test_from_timedelta():
    ti = TimeInterval(timedelta(seconds=2))
    assert ti.milliseconds == 2000
    assert ti.seconds == 2.0


def test_parse_seconds():
    assert TimeInterval("2s").seconds == 2.0


def test_parse_minutes():
    assert TimeInterval("1m").seconds == 60.0


def test_parse_hours():
    assert TimeInterval("1h").seconds == 3600.0


def test_parse_days():
    assert TimeInterval("1d").seconds == 86400.0


def test_parse_weeks():
    assert TimeInterval("1w").seconds == 604800.0


def test_parse_milliseconds():
    ti = TimeInterval("500mls")
    assert ti.milliseconds == 500


def test_parse_microseconds():
    ti = TimeInterval("1000mcs")
    assert ti.milliseconds == 1


def test_parse_multi_part():
    assert TimeInterval("1h 30m").seconds == 5400.0
