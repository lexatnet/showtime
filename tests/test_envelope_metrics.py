"""Конверт сообщения канала и метрики задержек.

Проверяется END STATE, а не факт вызова: слот получает ТОТ ЖЕ payload,
что отправили, метрики (протокол, сигнал) видят доставку, а отправка из
TARGET-стороны канала попадает в счётчик «отправлено без приёма».
Метки времени контролируются параметром ``t_created_ns`` у ``send`` —
поэтому age проверяется числом, без sleep.
"""

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal

from app.lib.channel.base import BaseChannel, SignalDecl, SignalDirection
from app.lib.channel.metrics import METRICS, ChannelMetrics, DurationHistogram
from app.lib.component.base.component import BaseComponent
from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.connection.envelope import MessageEnvelope, now_ns, unwrap
from app.lib.dto.connection.protocol import Protocol

MS = 1_000_000


class ProbeChannel(BaseChannel["ProbeChannel"]):
    """Канал-пустышка: payload-сигнал и запрос без payload."""

    s2t = Signal(object)
    bare = Signal()

    signal_decl = [
        SignalDecl("s2t", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("bare", SignalDirection.SOURCE_TO_TARGET, False),
    ]

    def __init__(self, parent=None, objectName="probe"):  # noqa: D107
        super().__init__(parent, objectName=objectName, protocol=Protocol.HOST)


class ProbeComponent(BaseComponent[BaseComponentConfig]):
    """Минимальный компонент: свой канал и без разбора протоколов."""

    def __init__(self, name: str = "probe-component"):  # noqa: D107
        super().__init__(
            None,
            component_config=BaseComponentConfig(
                type=ComponentType.CORE, name=name
            ),
        )
        self._channel: ProbeChannel | None = None

    @property
    def channel(self) -> ProbeChannel:
        """Собственный канал компонента (создаётся лениво)."""
        if self._channel is None:
            self._channel = ProbeChannel(objectName=f"{self.name}/probe")
        return self._channel


@pytest.fixture(autouse=True)
def _clean_metrics():
    """Метрики процессные — начинаем каждый тест с чистого сборщика."""
    METRICS.reset()
    yield
    METRICS.reset()


def _wire():
    """Собрать линк: компонент-источник, канал-линк и канал-приёмник."""
    source = ProbeComponent("src")
    target = ProbeChannel(objectName="dst")
    link = ProbeChannel(objectName="link")
    link.connect_source_channel(source.channel)
    link.connect_target_channel(target)
    link.mark_linking_complete()
    return source, target, link


def _metric_row(signal: str) -> dict[str, str]:
    """Выгрузить строку метрик пары (host, signal) как числа."""
    for row in METRICS.rows():
        if row["protocol"] == str(Protocol.HOST) and row["signal"] == signal:
            return row
    raise AssertionError(f"нет метрик для {signal}")


def test_slot_receives_same_payload(qapp):
    """Слот получает тот же объект payload, что отдали в send."""
    source, target, _link = _wire()
    payload = {"tags": ["x"]}
    received: list[object] = []
    target.s2t.connect(received.append)

    source.send(source.channel, source.channel.s2t, payload)

    assert received == [payload]
    assert received[0] is payload


def test_envelope_crosses_link_but_not_slots(qapp):
    """Конверт ходит по линку, а в канал компонента приходит payload."""
    source, target, link = _wire()
    on_link: list[object] = []
    on_target: list[object] = []
    link.s2t.connect(on_link.append)
    target.s2t.connect(on_target.append)

    source.send(source.channel, source.channel.s2t, "value")

    assert len(on_link) == 1
    assert isinstance(on_link[0], MessageEnvelope)
    assert on_link[0].payload == "value"
    assert on_target == ["value"]


def test_age_is_measured_from_created_mark(qapp):
    """age = t_sent − t_created: задержка подготовки 4 мс видна в метрике.

    Перцентиль приближённый — верхняя граница корзины, поэтому ожидание
    формулируется корзиной (2, 5] мс, а не точным числом.
    """
    source, target, _link = _wire()
    target.s2t.connect(lambda _payload: None)

    created = now_ns() - 4 * MS
    source.send(source.channel, source.channel.s2t, "x", t_created_ns=created)

    row = _metric_row("s2t")
    assert row["sent"] == "1"
    assert row["received"] == "1"
    assert row["sent_without_receipt"] == "0"
    assert float(row["age_p50_ms"]) == pytest.approx(5.0, abs=0.01)
    assert row["queue_count"] == "1"
    assert row["handler_count"] == "1"


def test_send_from_target_side_counts_without_receipt(qapp):
    """Отправка из TARGET-стороны не доставляется — видна счётчиком."""
    source, _target, link = _wire()
    victim = ProbeComponent("dst-component")
    link.connect_target_channel(victim.channel)
    victim.channel.mark_linking_complete()

    victim.send(victim.channel, victim.channel.s2t, "lost")

    assert METRICS.unreceived() == [f"{Protocol.HOST}:s2t"]
    row = _metric_row("s2t")
    assert row["sent"] == "1"
    assert row["received"] == "0"
    assert row["sent_without_receipt"] == "1"


def test_payloadless_signal_reaches_slot_without_envelope(qapp):
    """Запрос без payload уходит без конверта и без возраста."""
    source, target, _link = _wire()
    calls: list[int] = []
    target.bare.connect(lambda: calls.append(1))

    source.send(source.channel, source.channel.bare)

    assert calls == [1]
    row = _metric_row("bare")
    assert row["sent"] == "1"
    assert row["received"] == "1"
    assert row["age_count"] == "0"


def test_send_raises_before_linking_and_does_not_count(qapp):
    """Ранний send падает, слот молчит; счётчик отправки не растёт."""
    from app.lib.channel.base import ExceptionChannelNotReady

    source = ProbeComponent("early")
    link = ProbeChannel(objectName="link-early")
    link.connect_source_channel(source.channel)
    received: list[object] = []
    link.s2t.connect(received.append)

    with pytest.raises(ExceptionChannelNotReady):
        source.send(source.channel, source.channel.s2t, "x")

    assert received == []
    assert METRICS.rows() == []


def test_histogram_percentiles_use_buckets():
    """Перцентиль — верхняя граница корзины; хвост — наблюдённый максимум."""
    histogram = DurationHistogram()
    for value_ms in (0.3, 0.7, 1.4, 3.0, 8.0):
        histogram.add_ns(int(value_ms * MS))

    stats = histogram.stats()

    assert stats.count == 5
    assert stats.p50_ms == pytest.approx(1.0)
    assert stats.p95_ms == pytest.approx(10.0)
    assert stats.max_ms == pytest.approx(8.0)


def test_collector_counts_and_resets():
    """Коллектор считает пары независимо и очищается reset()."""
    collector = ChannelMetrics()
    collector.record_sent("p", "a")
    collector.record_received("p", "a", age_ns=2 * MS, queue_ns=MS, handler_ns=3 * MS)
    collector.record_sent("p", "b")

    rows = {row["signal"]: row for row in collector.rows()}

    assert rows["a"]["received"] == "1"
    assert rows["a"]["sent_without_receipt"] == "0"
    assert rows["b"]["sent_without_receipt"] == "1"
    assert collector.unreceived() == ["p:b"]

    collector.reset()
    assert collector.rows() == []
    assert collector.unreceived() == []


def test_export_csv_writes_rows(tmp_path):
    """Выгрузка пишет шапку и по строке на пару (протокол, сигнал)."""
    METRICS.record_sent("p", "a")
    METRICS.record_received("p", "a", age_ns=MS)
    path = tmp_path / "metrics.csv"

    METRICS.export_csv(path)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("protocol,signal,sent,received")
    assert lines[1].startswith("p,a,1,1,0")
    assert len(lines) == 2


def test_unwrap_tolerates_raw_payload():
    """Разворот конверта не ломает прямой emit голого payload."""
    envelope = MessageEnvelope(payload=7, t_created_ns=1, t_sent_ns=2)

    assert unwrap(envelope) == 7
    assert unwrap(7) == 7
    assert unwrap(None) is None
