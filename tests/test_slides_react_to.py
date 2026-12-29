"""`react_to` в slides_stream: какие источники битов двигают слайды.

Три состояния поля:

- ``None`` (не задано) — биты всех подключённых источников (поведение до
  появления поля, регрессия проверяется отдельно);
- ``[]`` — ни один источник (слайды двигаются только вручную);
- список имён — только перечисленные компоненты.

Плюс контракт срока: у принятого распознанного бита нет плановой точки,
поэтому слайд и предсказание уходят без `t_due` (иначе срок в прошлом даёт
мгновенный показ и ложное опоздание в метрике).
"""

from fractions import Fraction

import pytest

from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlChannel,
)
from app.lib.component.slides_stream.base.component import BaseSlidesStreamComponent
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)

MS = 1_000_000
T_BEAT_NS = 1_000 * MS
TIMELINE = "main-beats-stream"
AUDIO = "main-audio-stream"


def _beat(source: str, origin: BeatOrigin, t_ns: int | None = None) -> Beat:
    return Beat(
        pattern_id="p1",
        pattern_name="rock",
        pattern_part=PatternPart(Fraction(1, 2)),
        pattern_accent=PatternAccent(Fraction("1/2")),
        source=source,
        origin=origin,
        t_ns=t_ns,
    )


def _stream(qapp, react_to, hooks=None):
    """Слайдстрим с линками; возвращает компонент и снятые сообщения."""
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM,
            name="stream",
            hooks=hooks or {},
            react_to=react_to,
        ),
    )
    stream.playlist.slides = [Slide(path="a"), Slide(path="b")]
    stream.playlist.set_current(0)

    slides_link = SlidesStreamChannel(parent=qapp, objectName="slides-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=slides_link)
    control_link = SlidesStreamControlChannel(parent=qapp, objectName="control-link")
    stream.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    slides_link.mark_linking_complete()
    control_link.mark_linking_complete()

    slides: list = []
    predictions: list = []
    slides_link.signal_slide.connect(slides.append)
    slides_link.signal_prediction.connect(predictions.append)
    return stream, slides, predictions


def _link_beats_source(qapp, stream, name: str) -> BeatsStreamChannel:
    """Подключить ещё один источник beats_stream (линк-канал)."""
    link = BeatsStreamChannel(parent=qapp, objectName=name)
    stream.connect_channel(role=ConnectionRole.TARGET, channel=link)
    link.mark_linking_complete()
    return link


def test_none_reacts_to_every_source(qapp):
    """`react_to` не задан — слайд двигают биты любого источника."""
    stream, slides, _ = _stream(qapp, react_to=None)
    stream.on_signal_beats_stream_beat(
        _beat(AUDIO, BeatOrigin.AUDIO, t_ns=T_BEAT_NS)
    )
    assert len(slides) == 1
    assert slides[0].payload.path == "b"


def test_empty_list_reacts_to_nothing(qapp):
    """`react_to: []` — ни один источник не двигает слайд."""
    stream, slides, _ = _stream(qapp, react_to=[])
    stream.on_signal_beats_stream_beat(
        _beat(TIMELINE, BeatOrigin.TIMELINE, t_ns=T_BEAT_NS)
    )
    stream.on_signal_beats_stream_beat(
        _beat(AUDIO, BeatOrigin.AUDIO, t_ns=T_BEAT_NS)
    )
    assert slides == []


def test_list_filters_audio_beat_and_hook(qapp):
    """Бит не из списка не двигает слайд и не попадает в хук."""
    stream, slides, _ = _stream(
        qapp, react_to=[TIMELINE], hooks={"on_recept_beat": "set_next_slide()"}
    )
    stream.on_signal_beats_stream_beat(
        _beat(AUDIO, BeatOrigin.AUDIO, t_ns=T_BEAT_NS)
    )
    assert slides == []
    assert stream.playlist.current_index == 0

    stream.on_signal_beats_stream_beat(
        _beat(TIMELINE, BeatOrigin.TIMELINE, t_ns=T_BEAT_NS)
    )
    assert stream.playlist.current_index == 1


def test_rejected_beat_does_not_become_last_beat(qapp):
    """Ручной NEXT_SLIDE берёт срок у последнего ПРИНЯТОГО бита."""
    stream, slides, _ = _stream(qapp, react_to=[TIMELINE])
    stream.on_signal_beats_stream_beat(
        _beat(TIMELINE, BeatOrigin.TIMELINE, t_ns=T_BEAT_NS)
    )
    stream.on_signal_beats_stream_beat(
        _beat(AUDIO, BeatOrigin.AUDIO, t_ns=T_BEAT_NS + 50 * MS)
    )
    slides.clear()

    stream.on_signal_slides_stream_control_action(
        SlidesStreamControlActionData(action=SlidesStreamControlAction.NEXT_SLIDE)
    )

    assert len(slides) == 1
    assert slides[0].t_due_ns == T_BEAT_NS, "срок взят у отклонённого аудио-бита"


def test_accepted_audio_beat_has_no_deadline(qapp):
    """Принятый распознанный бит: слайд двигается, срока нет."""
    stream, slides, predictions = _stream(qapp, react_to=None)
    stream.on_signal_beats_stream_beat(
        _beat(AUDIO, BeatOrigin.AUDIO, t_ns=T_BEAT_NS)
    )
    assert len(slides) == 1
    assert slides[0].t_due_ns is None
    assert predictions[0].t_due_ns is None
    assert predictions[0].payload.t_due_ns is None


def test_warning_when_multiple_sources_and_react_to_unset(qapp, monkeypatch):
    """Два источника и незаданное поле — предупреждение в лог."""
    stream, _, _ = _stream(qapp, react_to=None)
    warnings: list[tuple] = []
    monkeypatch.setattr(
        stream.logger, "warning", lambda *args, **kwargs: warnings.append(args)
    )
    _link_beats_source(qapp, stream, "beats-link-1")
    _link_beats_source(qapp, stream, "beats-link-2")
    assert len(warnings) == 1
    assert "react_to" in warnings[0][0]


def test_no_warning_when_react_to_set(qapp, monkeypatch):
    """С заданным `react_to` предупреждения нет."""
    stream, _, _ = _stream(qapp, react_to=[TIMELINE])
    warnings: list[tuple] = []
    monkeypatch.setattr(
        stream.logger, "warning", lambda *args, **kwargs: warnings.append(args)
    )
    _link_beats_source(qapp, stream, "beats-link-1")
    _link_beats_source(qapp, stream, "beats-link-2")
    assert warnings == []


def test_schema_three_states():
    """Схема принимает отсутствие поля, null, [] и список имён."""
    from app.lib.config.component.slides_stream.base.schema import (
        BaseSlidesStreamComponentConfigSchema,
    )

    schema = BaseSlidesStreamComponentConfigSchema()
    base = {"name": "s", "type": "slides_stream", "hooks": {}}
    assert schema.load(dict(base)).react_to is None
    assert schema.load({**base, "react_to": None}).react_to is None
    assert schema.load({**base, "react_to": []}).react_to == []
    assert schema.load({**base, "react_to": [TIMELINE]}).react_to == [TIMELINE]


def test_schema_rejects_non_string_items():
    """Список имён — только строки."""
    from marshmallow import ValidationError

    from app.lib.config.component.slides_stream.base.schema import (
        BaseSlidesStreamComponentConfigSchema,
    )

    schema = BaseSlidesStreamComponentConfigSchema()
    with pytest.raises(ValidationError):
        schema.load(
            {
                "name": "s",
                "type": "slides_stream",
                "hooks": {},
                "react_to": [1],
            }
        )
