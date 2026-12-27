"""BeatInfo: один источник в виджете и честная длина паттерна.

Два правила:

- распознанные биты (``origin == AUDIO``) показываются только пока не пришёл
  ни один бит таймлайна: у них нет паттерна, а `pattern_*` — фиктивные поля
  (энергия онсета, ``index % beats_per_pattern``), и в смешанном потоке они
  заставляли имя паттерна мигать, а историю акцентов — мешать две шкалы;
- длина паттерна для прогресс-бара и StepsBar — максимум знаменателя по
  истории: `Fraction(0, 4)` сокращается в `0/1`, `2/4` — в `1/2`, поэтому
  знаменатель текущей дроби длиной не является.
"""

from fractions import Fraction

from app.lib.component.ui.main.beat_info import BeatInfo
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart

TIMELINE = "main-beats-stream"
AUDIO = "main-audio-stream"


def _timeline_beat(pattern: str, part: int, length: int, accent: int = 1) -> Beat:
    return Beat(
        pattern_id=pattern,
        pattern_name=pattern,
        pattern_part=PatternPart(Fraction(part, length)),
        pattern_accent=PatternAccent(Fraction(accent, 4)),
        source=TIMELINE,
        origin=BeatOrigin.TIMELINE,
    )


def _audio_beat(index: int = 0, accent: float = 0.83) -> Beat:
    return Beat(
        pattern_id="audio",
        pattern_name="audio",
        pattern_part=PatternPart(Fraction(index % 4, 4)),
        pattern_accent=PatternAccent(Fraction(round(accent * 100), 100)),
        source=AUDIO,
        origin=BeatOrigin.AUDIO,
    )


def _widget(qapp) -> BeatInfo:
    widget = BeatInfo()
    widget.resize(300, 300)
    return widget


def test_audio_beats_ignored_after_timeline(qapp):
    """В смешанном потоке поля паттерна не мигают от распознанных битов."""
    widget = _widget(qapp)
    widget.on_beat(_timeline_beat("pattern-1", 1, 4))

    widget.on_beat(_audio_beat(1))

    assert widget._pattern_name_display.text.text() == "pattern-1"
    assert widget._pattern_part_display.text.text() == "1/4"
    assert widget._pattern_accent_display.text.text() == "1/4"
    assert [str(v) for v in widget._accent_history_display.history] == [
        "None",
        "None",
        "None",
        "None",
        "None",
        "1/4",
    ]


def test_audio_only_stream_keeps_widget_alive(qapp):
    """Конфигурация без таймлайна: виджет показывает детекцию, а не пустоту."""
    widget = _widget(qapp)
    widget.on_beat(_audio_beat(2))

    assert widget._pattern_name_display.text.text() == "audio"
    assert widget._pattern_part_display.text.text() == "1/2"
    assert widget._accent_history_display.history[-1] == Fraction(83, 100)


def test_steps_are_pattern_length_not_fraction_denominator(qapp):
    """Прогресс-бар и StepsBar идут по длине паттерна, а не по знаменателю."""
    widget = _widget(qapp)
    for part in (1, 2, 3, 4):
        widget.on_beat(_timeline_beat("pattern-1", part, 4))

    assert widget._current_beat_steps == 4
    assert widget._progress.maximum() == 4
    assert widget._progress.value() == 4
    assert widget._pattern_step_display.steps == 4
    assert widget._pattern_step_display.value == Fraction(1)


def test_pattern_change_resets_steps(qapp):
    """Смена паттерна пересобирает длину: у нового она своя."""
    widget = _widget(qapp)
    for part in (1, 2, 3, 4):
        widget.on_beat(_timeline_beat("pattern-1", part, 4))
    for part in (1, 2, 3):
        widget.on_beat(_timeline_beat("pattern-2", part, 3))

    assert widget._current_beat_steps == 3
    assert widget._progress.maximum() == 3
    assert widget._pattern_step_display.steps == 3
