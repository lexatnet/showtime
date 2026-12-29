"""Срок у слайдов: `t_due` в slides_stream, lookahead и подготовка к сроку.

Проверяется END STATE, а не факт вызова:

- слайд и предсказание несут срок показа в конверте (``envelope.t_due_ns``),
  а предсказание дублирует его в payload;
- у слайда срок — текущая точка сетки, у предсказания — следующая точка
  (``Beat.next_ns``) из phase-режима таймлайна;
- без меток (распознанный бит, off/tempo) поведение прежнее: сроков нет,
  слайд меняется по приходу бита;
- хук ``on_prediction`` получает ``beat.next_ns`` (lookahead);
- опоздание относительно срока считается на границе линка метриками;
- дисплей готовит кандидатов к ``t_due − RENDER_LEAD_MS`` и считает
  «подготовлено вовремя / с опозданием».
"""

# pylint: disable=protected-access

import sys
import time
from fractions import Fraction
from pathlib import Path

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication, Signal
from PySide6.QtGui import QColor, QImage

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.metrics import METRICS
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import SlidesStreamControlChannel
from app.lib.component.base.component import BaseComponent
from app.lib.component.slides_stream.base.component import BaseSlidesStreamComponent
from app.lib.component.ui.main.display import RENDER_LEAD_MS, Display
from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.connection.envelope import now_ns
from app.lib.dto.connection.protocol import Protocol

MS = 1_000_000
T_BEAT_NS = 1_000 * MS
PERIOD_NS = 500 * MS


def _beat(t_ns: int | None = None, next_ns: int | None = None) -> Beat:
    return Beat(
        pattern_id="p1",
        pattern_name="rock",
        pattern_part=PatternPart(Fraction(1, 2)),
        pattern_accent=PatternAccent(Fraction("1/2")),
        source="test-timeline",
        t_ns=t_ns,
        next_ns=next_ns,
    )


def _stream(qapp):
    """Слайдстрим с двумя каналами, слинкованными на пустые линки."""
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM, name="stream", hooks={}
        ),
    )
    stream.playlist.slides = [Slide(path="a"), Slide(path="b")]
    stream.playlist.set_current(0)

    slides_link = SlidesStreamChannel(parent=qapp, objectName="slides-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=slides_link)
    control_link = SlidesStreamControlChannel(
        parent=qapp, objectName="control-link"
    )
    stream.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    slides_link.mark_linking_complete()
    control_link.mark_linking_complete()

    slides: list = []
    predictions: list = []
    # канал-линк отдаёт конверт: payload и срок берём оттуда
    slides_link.signal_slide.connect(slides.append)
    slides_link.signal_prediction.connect(predictions.append)
    return stream, slides, predictions


def test_slide_and_prediction_carry_deadlines(qapp):
    """Слайд — срок текущей точки сетки, предсказание — следующей (lookahead)."""
    stream, slides, predictions = _stream(qapp)

    stream.on_signal_beats_stream_beat(
        _beat(t_ns=T_BEAT_NS, next_ns=T_BEAT_NS + PERIOD_NS)
    )

    assert len(slides) == 1 and len(predictions) == 1
    assert slides[0].payload.path == "b"
    assert slides[0].t_due_ns == T_BEAT_NS
    assert predictions[0].t_due_ns == T_BEAT_NS + PERIOD_NS
    assert predictions[0].payload.t_due_ns == T_BEAT_NS + PERIOD_NS
    assert [slide.path for slide in predictions[0].payload.slides] == ["a"]


def test_without_marks_behaviour_unchanged(qapp):
    """Регрессия: бит без меток — слайд на приход бита, сроков нет."""
    stream, slides, predictions = _stream(qapp)

    stream.on_signal_beats_stream_beat(_beat())

    assert len(slides) == 1 and len(predictions) == 1
    assert slides[0].payload.path == "b"
    assert slides[0].t_due_ns is None
    assert predictions[0].t_due_ns is None
    assert predictions[0].payload.t_due_ns is None


def test_prediction_hook_sees_next_ns(qapp):
    """Хук on_prediction получает срок следующей точки сетки (lookahead)."""
    sys.path.insert(0, str(Path(__file__).parent))
    from test_slides_stream_prediction import make_api as make_prediction_api

    api, component = make_prediction_api(
        params={
            "on_prediction": (
                "if load_from_context('beat.next_ns'):\n"
                "    predict([get_slides()[0]])\n"
                "else:\n"
                "    predict([get_slides()[1]])\n"
            )
        }
    )
    component.playlist.slides = [Slide(path="a"), Slide(path="b")]
    component.playlist.set_current(0)

    with_next = api.on_prediction(beat=_beat(t_ns=T_BEAT_NS, next_ns=9_999))
    without_next = api.on_prediction(beat=_beat(t_ns=T_BEAT_NS))

    assert [slide.path for slide in with_next] == ["a"]
    assert [slide.path for slide in without_next] == ["b"]


def test_schema_allows_prediction_hook():
    """Хук on_prediction настраивается конфигом (иначе lookahead не включить).

    Раньше рантайм читал ``on_prediction`` и доки его описывали, а схема
    отвергала ключ: конфиг с хуком не загружался.
    """
    from marshmallow import ValidationError

    from app.lib.config.component.slides_stream.base.schema import (
        BaseSlidesStreamComponentConfigSchema,
    )

    schema = BaseSlidesStreamComponentConfigSchema()
    loaded = schema.load(
        {
            "type": "slides_stream",
            "name": "stream",
            "hooks": {"on_prediction": "/path/predict.py"},
        }
    )

    assert loaded.hooks == {"on_prediction": "/path/predict.py"}
    with pytest.raises(ValidationError):
        schema.load(
            {
                "type": "slides_stream",
                "name": "stream",
                "hooks": {"on_unknown_hook": "/path/x.py"},
            }
        )


class _ProbeChannel(BaseChannel["_ProbeChannel"]):
    """Канал-пустышка: один payload-сигнал источника."""

    s2t = Signal(object)

    signal_decl = [SignalDecl("s2t", SignalDirection.SOURCE_TO_TARGET)]

    def __init__(self, parent=None, objectName="probe"):  # noqa: D107
        super().__init__(parent, objectName=objectName, protocol=Protocol.HOST)


class _ProbeComponent(BaseComponent[BaseComponentConfig]):
    """Минимальный компонент с единственным каналом."""

    def __init__(self, name: str = "probe-component"):  # noqa: D107
        super().__init__(
            None,
            component_config=BaseComponentConfig(
                type=ComponentType.CORE, name=name
            ),
        )
        self._channel: _ProbeChannel | None = None

    @property
    def channel(self) -> _ProbeChannel:
        """Собственный канал компонента (создаётся лениво)."""
        if self._channel is None:
            self._channel = _ProbeChannel(objectName=f"{self.name}/probe")
        return self._channel


@pytest.fixture(autouse=True)
def _clean_metrics():
    """Метрики процессные — каждый тест начинает с чистого сборщика."""
    METRICS.reset()
    yield
    METRICS.reset()


def _late_row() -> dict[str, str]:
    """Строка метрик пары (host, s2t)."""
    for row in METRICS.rows():
        if row["protocol"] == str(Protocol.HOST) and row["signal"] == "s2t":
            return row
    raise AssertionError("нет метрик для s2t")


def _wire(qapp):
    """Линк: компонент-источник → канал-линк → канал-приёмник."""
    source = _ProbeComponent("src")
    target = _ProbeChannel(objectName="dst")
    link = _ProbeChannel(objectName="link")
    link.connect_source_channel(source.channel)
    link.connect_target_channel(target)
    link.mark_linking_complete()
    target.s2t.connect(lambda _payload: None)
    # ссылки держим: без них Qt-объекты линка и приёмника собрал бы GC и
    # доставки не было бы вовсе (received == 0), что маскирует метрику
    return source, link, target


def test_late_delivery_is_counted(qapp):
    """Доставка позже срока попадает в счётчик late и в гистограмму."""
    source, _link, _target = _wire(qapp)

    source.send(
        source.channel,
        source.channel.s2t,
        "x",
        t_due_ns=now_ns() - 4 * MS,
    )

    row = _late_row()
    assert row["due_count"] == "1"
    assert row["late"] == "1"
    # перцентиль — верхняя граница корзины: опоздание чуть больше 4 мс
    # попадает в корзину 5 мс (доставка занимает доли мс)
    assert float(row["late_p95_ms"]) == pytest.approx(5.0, abs=0.01)


def test_on_time_delivery_is_not_late(qapp):
    """Доставка раньше срока: due_count растёт, late — нет."""
    source, _link, _target = _wire(qapp)

    source.send(
        source.channel,
        source.channel.s2t,
        "x",
        t_due_ns=now_ns() + 100 * MS,
    )
    # сообщение без срока (control-каналы) в политику не попадает
    source.send(source.channel, source.channel.s2t, "y")

    row = _late_row()
    assert row["due_count"] == "1"
    assert row["late"] == "0"
    assert row["late_p95_ms"] == ""


def _png(tmp_path, name: str = "slide.png") -> str:
    """Записать маленький PNG и вернуть путь (кеш декодирует реальный файл)."""
    image = QImage(16, 16, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    path = tmp_path / name
    assert image.save(str(path))
    return str(path)


def _spin(seconds: float) -> None:
    """Прокрутить события GUI: таймеры дисплея и фоновый декод."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.001)


def test_prepare_slides_waits_for_deadline_and_counts(qapp, tmp_path):
    """Подготовка к сроку откладывается и укладывается в дедлайн."""
    display = Display()
    path = _png(tmp_path)
    due_ns = time.monotonic_ns() + 200 * MS

    display.prepare_slides([path], t_due_ns=due_ns)

    # раньше, чем (t_due − RENDER_LEAD_MS), декод не запускается
    assert display.prepared_in_time == 0
    assert display._pixmap_cache._cache_peek(path) is None
    assert display.prepare_timer.isActive()

    _spin(0.5)

    assert display.prepare_stats == (1, 0)
    assert display._pixmap_cache._cache_peek(path) is not None


def test_prepare_slides_late_is_counted(qapp, tmp_path):
    """Срок уже прошёл: подготовка идёт сразу и помечается опоздавшей."""
    display = Display()
    path = _png(tmp_path)

    display.prepare_slides([path], t_due_ns=time.monotonic_ns() - MS)
    _spin(0.4)

    assert display.prepare_stats == (0, 1)


def test_prepare_slides_without_deadline_prepares_immediately(qapp, tmp_path):
    """Старый путь без срока: подготовка сразу и без счётчиков."""
    display = Display()
    path = _png(tmp_path)

    display.prepare_slides([path])
    _spin(0.4)

    assert display.prepare_stats == (0, 0)
    assert display._pixmap_cache._cache_peek(path) is not None
    assert RENDER_LEAD_MS > 0
