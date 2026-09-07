from datetime import datetime, timedelta

from app.lib.component.ui.main.tap import Tap
from app.lib.component.ui.main.tap_receptor import TapReceptor


def _tap(offset_sec, base=None):
    base = base or datetime(2026, 1, 1, 12, 0, 0)
    return Tap(created=base + timedelta(seconds=offset_sec))


def test_bpm_requires_two_taps():
    tr = TapReceptor()
    tr.recept_tap(tap=_tap(0))
    assert tr.bpm is None


def test_bpm_median_halvesecond_spacing():
    tr = TapReceptor()
    tr.recept_tap(tap=_tap(0))
    tr.recept_tap(tap=_tap(0.5))
    tr.recept_tap(tap=_tap(1.0))
    assert tr.bpm == 120.0


def test_bpm_skips_non_positive_deltas():
    tr = TapReceptor()
    tr.recept_tap(tap=_tap(0))
    tr.recept_tap(tap=_tap(0.5))
    tr.recept_tap(tap=_tap(1.0))
    tr.recept_tap(tap=_tap(1.0))
    assert tr.bpm == 120.0


def test_clear_taps_resets():
    tr = TapReceptor()
    tr.recept_tap(tap=_tap(0))
    tr.recept_tap(tap=_tap(0.5))
    tr.clear_taps()
    assert tr.taps == []


def test_tap_more_than_30s_clears_window():
    tr = TapReceptor()
    tr.recept_tap(tap=_tap(0))
    tr.recept_tap(tap=_tap(0.5))
    tr.recept_tap(tap=_tap(40))
    assert tr.bpm is None
