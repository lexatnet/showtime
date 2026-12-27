"""Предсказание следующего слайда: дефолт, хук on_prediction."""

# pylint: disable=protected-access

import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_slides_stream_api import FakeComponent, FakeLogger  # noqa: E402

from app.lib.component.slides_stream.base.api import BaseSlidesStreamAPI
from app.lib.component.slides_stream.base.playlist import Playlist
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.slides_source.slide import Slide


def make_api(params=None):
    component = FakeComponent()
    component.playlist = Playlist()
    # slides и playlist должны показывать одно и то же (как в реальном
    # компоненте): свойство читает плейлист
    component.playlist.slides = []
    type(component).slides = property(
        lambda self: self.playlist.slides,
        lambda self, value: setattr(self.playlist, "slides", value),
    )
    api = BaseSlidesStreamAPI(
        component=component, logger=FakeLogger(), params=params or {}
    )
    return api, component


def make_beat(accent: str = "0") -> Beat:
    return Beat(
        pattern_id="p1",
        pattern_name="rock",
        pattern_part=PatternPart(Fraction(1, 2)),
        pattern_accent=PatternAccent(Fraction(accent)),
        source="test-timeline",
    )


def test_prediction_default_next_playlist_slide():
    """Без хука: кандидат — следующий слайд плейлиста за текущим."""
    api, component = make_api()
    component.playlist.slides = [Slide(path="a"), Slide(path="b"), Slide(path="c")]
    component.playlist.set_current(0)

    candidates = api.on_prediction(beat=make_beat())

    assert [s.path for s in candidates] == ["b"]


def test_prediction_default_wraps_around():
    """Плейлист циклический: за последним — первый."""
    api, component = make_api()
    component.playlist.slides = [Slide(path="a"), Slide(path="b")]
    component.playlist.set_current(1)

    candidates = api.on_prediction(beat=None)

    assert [s.path for s in candidates] == ["a"]


def test_prediction_single_slide_playlist_returns_empty():
    """Один слайд в плейлисте — предсказывать нечего."""
    api, component = make_api()
    component.playlist.slides = [Slide(path="a")]

    assert api.on_prediction(beat=None) == []


def test_prediction_hook_script_multiple_candidates():
    """Хук on_prediction возвращает нескольких кандидатов через predict()."""
    api, component = make_api(
        params={
            "on_prediction": (
                "if load_from_context('beat.pattern_accent') > 0:\n"
                "    predict([get_slides()[1], get_slides()[2]])\n"
                "else:\n"
                "    predict([get_slides()[0]])\n"
            )
        }
    )
    component.playlist.slides = [
        Slide(path="a"),
        Slide(path="b"),
        Slide(path="c"),
    ]

    hard = api.on_prediction(beat=make_beat(accent="1/2"))
    assert [s.path for s in hard] == ["b", "c"]

    soft = api.on_prediction(beat=make_beat(accent="0"))
    assert [s.path for s in soft] == ["a"]


def test_prediction_hook_dedupe_then_default_fallback():
    """Дубликаты схлопываются; хук без predict → дефолт (сосед плейлиста)."""
    api, component = make_api(
        params={"on_prediction": "predict([get_slides()[0], get_slides()[0]])"}
    )
    component.playlist.slides = [Slide(path="a"), Slide(path="b")]
    component.playlist.set_current(0)

    # дубликат добавлен один раз
    assert [s.path for s in api.on_prediction(beat=make_beat())] == ["a"]

    api2, component2 = make_api(params={"on_prediction": "var_result = 1"})
    component2.playlist.slides = [Slide(path="a"), Slide(path="b")]
    component2.playlist.set_current(0)
    fallback = api2.on_prediction(beat=make_beat())
    assert [s.path for s in fallback] == ["b"]
