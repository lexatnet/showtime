from fractions import Fraction

import pytest

from app.lib.component.beats_stream.timeline.pattern import Pattern


def _pattern():
    return Pattern(id="p1", name="pat", structure=[1, 1, 2, 0])


def test_length_depth_accents():
    p = _pattern()
    assert p.length == 4
    assert p.depth == 3
    assert sorted(p.accents) == [0, 1, 2]


def test_accent_fraction():
    p = _pattern()
    acc = p.accent(0)
    assert acc.value == Fraction(2, 3)


def test_part_fraction():
    p = _pattern()
    part = p.part(0)
    assert part.value == Fraction(1, 4)


def test_has_beat():
    p = _pattern()
    assert p.has_beat(3) is True
    assert p.has_beat(4) is False


def test_beat_in_range():
    p = _pattern()
    beat = p.beat(0)
    assert beat is not None
    assert beat.pattern_id == "p1"
    assert beat.pattern_name == "pat"


def test_beat_out_of_range_returns_none():
    p = _pattern()
    assert p.beat(4) is None


def test_non_accent_part_different_accent():
    p = _pattern()
    # beat 2 (structure value 2) - второй акцент из уникальных [0,1,2]
    acc = p.accent(2)
    assert acc.value == Fraction(3, 3)
