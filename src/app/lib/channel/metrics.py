"""Метрики каналов: возраст, очередь, обработчик и «отправлено без приёма».

Метрики — диагностика, а не контракт поведения: ни один компонент не читает
их для решений. Собираются по паре (протокол, сигнал):

- ``age`` — ``t_sent − t_created``: сколько источник думал до отправки
  (хук, декод, вычисление);
- ``queue`` — ``t_slot − t_sent``: ожидание сообщения в очереди. Внутри
  одного потока Qt соединяет сигнал со слотом прямым вызовом — очереди нет,
  и ``queue`` там ноль; осмысленна только на переходе потоков
  (worker → GUI);
- ``handler`` — ``t_done − t_slot``: длительность обработчика. Меряется
  только при прямой доставке в том же потоке; для queued-доставки метрика
  не снимается (``emit`` возвращается сразу, работа идёт позже);
- ``sent``/``received`` — счётчики. ``sent_without_receipt`` вскрывает emit
  из TARGET-стороны канала: сигнал уходит в свой канал и ни одному
  получателю не доставляется (раньше такое гасилось ``try/except`` молча);
- ``due_count``/``late``/``late_*`` — политика просрочки timing-сигналов:
  сколько доставок несли срок ``t_due_ns``, сколько из них пришло позже
  срока и насколько позже (гистограмма только по опоздавшим). Опоздание
  меряется на границе линка; что с ним делает получатель — его политика
  (``beats_stream`` пропускает, ``slides_stream`` показывает сразу).

Гистограмма фиксированная (границы корзин), а не список значений: иначе
метрики сами станут утечкой памяти на горячем пути. Перцентиль приближённый —
верхняя граница корзины, в которую попал ранг; для диагностики задержек
точности корзин (шаг ~2x) достаточно. Обязательный контроль влияния метрик на
измеряемое — проба пауз GUI (``jank_probe``) до и после.
"""

import csv
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

#: Границы корзин гистограммы длительностей, мс (~2x на корзину + хвост).
HISTOGRAM_BOUNDS_MS: tuple[float, ...] = (
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.0,
    5.0,
    10.0,
    20.0,
    50.0,
    100.0,
    250.0,
    500.0,
    1000.0,
    5000.0,
)

#: Колонки CSV-выгрузки метрик (порядок = порядок в файле).
CSV_COLUMNS: tuple[str, ...] = (
    "protocol",
    "signal",
    "sent",
    "received",
    "sent_without_receipt",
    "age_count",
    "age_p50_ms",
    "age_p95_ms",
    "age_max_ms",
    "queue_count",
    "queue_p50_ms",
    "queue_p95_ms",
    "queue_max_ms",
    "handler_count",
    "handler_p50_ms",
    "handler_p95_ms",
    "handler_max_ms",
    "due_count",
    "late",
    "late_p95_ms",
    "late_max_ms",
)


def _round_ms(value: float | None) -> str:
    """Отформатировать мс для CSV: пусто при отсутствии, иначе 3 знака."""
    return "" if value is None else f"{value:.3f}"


@dataclass(frozen=True)
class HistogramStats:
    """Сводка гистограммы: объём выборки, приближённые перцентили и максимум."""

    count: int
    p50_ms: float | None
    p95_ms: float | None
    max_ms: float | None


class DurationHistogram:
    """Фиксированная гистограмма длительностей в наносекундах.

    Значения раскладываются по корзинам границ ``bounds_ms``; перцентиль
    отдаётся верхней границей корзины (для последней корзины — наблюдённым
    максимумом). Память постоянна: ``len(bounds) + 1`` счётчиков.
    """

    def __init__(self, bounds_ms: tuple[float, ...] = HISTOGRAM_BOUNDS_MS) -> None:
        """Создать пустую гистограмму с заданными границами корзин."""
        self._bounds_ms = bounds_ms
        self._bounds_ns = [int(bound * 1_000_000) for bound in bounds_ms]
        self._counts = [0] * (len(self._bounds_ns) + 1)
        self._count = 0
        self._max_ns = 0

    def add_ns(self, value_ns: int) -> None:
        """Учесть одно наблюдение длительности.

        Args:
            value_ns: Длительность в наносекундах.
        """
        if value_ns < 0:
            value_ns = 0
        for index, bound in enumerate(self._bounds_ns):
            if value_ns <= bound:
                self._counts[index] += 1
                break
        else:
            self._counts[-1] += 1
        self._count += 1
        if value_ns > self._max_ns:
            self._max_ns = value_ns

    @property
    def count(self) -> int:
        """Число учтённых наблюдений."""
        return self._count

    def percentile_ms(self, quantile: float) -> float | None:
        """Приближённый перцентиль по корзинам.

        Args:
            quantile: Доля от 0 до 1 (например, 0.5 или 0.95).

        Returns:
            Верхняя граница корзины с искомым рангом, мс; ``None`` — нет
            наблюдений.
        """
        if self._count == 0:
            return None
        rank = max(1, int(round(quantile * self._count)))
        cumulative = 0
        for index, count in enumerate(self._counts):
            cumulative += count
            if cumulative >= rank:
                if index < len(self._bounds_ms):
                    return self._bounds_ms[index]
                return self._max_ns / 1_000_000
        return self._max_ns / 1_000_000

    def stats(self) -> HistogramStats:
        """Снять сводку гистограммы.

        Returns:
            ``HistogramStats`` с объёмом, p50/p95 и максимумом в мс.
        """
        if self._count == 0:
            return HistogramStats(count=0, p50_ms=None, p95_ms=None, max_ms=None)
        return HistogramStats(
            count=self._count,
            p50_ms=self.percentile_ms(0.5),
            p95_ms=self.percentile_ms(0.95),
            max_ms=self._max_ns / 1_000_000,
        )


@dataclass
class SignalMetrics:
    """Метрики одной пары (протокол, сигнал)."""

    sent: int = 0
    received: int = 0
    #: сколько доставок несли срок ``t_due_ns``
    due_count: int = 0
    #: сколько из них пришло позже срока
    late: int = 0
    age: DurationHistogram = field(default_factory=DurationHistogram)
    queue: DurationHistogram = field(default_factory=DurationHistogram)
    handler: DurationHistogram = field(default_factory=DurationHistogram)
    #: опоздание относительно срока, только по просроченным доставкам
    lateness: DurationHistogram = field(default_factory=DurationHistogram)

    @property
    def sent_without_receipt(self) -> int:
        """Сколько отправок не дошло ни до одного получателя.

        ``sent`` и ``received`` считаются на каждое сообщение, поэтому у
        источника с несколькими получателями ``received > sent`` — норма.
        Ненулевое значение здесь означает, что сигнал не дошёл вообще.
        """
        return self.sent if self.received == 0 else 0

    def row(self, protocol: str, signal: str) -> dict[str, str]:
        """Строка CSV-выгрузки для этой пары.

        Args:
            protocol: Имя протокола.
            signal: Имя сигнала.

        Returns:
            Словарь колонок CSV.
        """
        age = self.age.stats()
        queue = self.queue.stats()
        handler = self.handler.stats()
        lateness = self.lateness.stats()
        return {
            "protocol": protocol,
            "signal": signal,
            "sent": str(self.sent),
            "received": str(self.received),
            "sent_without_receipt": str(self.sent_without_receipt),
            "age_count": str(age.count),
            "age_p50_ms": _round_ms(age.p50_ms),
            "age_p95_ms": _round_ms(age.p95_ms),
            "age_max_ms": _round_ms(age.max_ms),
            "queue_count": str(queue.count),
            "queue_p50_ms": _round_ms(queue.p50_ms),
            "queue_p95_ms": _round_ms(queue.p95_ms),
            "queue_max_ms": _round_ms(queue.max_ms),
            "handler_count": str(handler.count),
            "handler_p50_ms": _round_ms(handler.p50_ms),
            "handler_p95_ms": _round_ms(handler.p95_ms),
            "handler_max_ms": _round_ms(handler.max_ms),
            "due_count": str(self.due_count),
            "late": str(self.late),
            "late_p95_ms": _round_ms(lateness.p95_ms),
            "late_max_ms": _round_ms(lateness.max_ms),
        }


class ChannelMetrics:
    """Сборщик метрик каналов; потокобезопасен (worker пишет по queued-сигналу).

    Один экземпляр на процесс (``METRICS``): метрики должны складываться в
    одно место, иначе выгрузка покажет только то, что писалось последним.
    """

    def __init__(self) -> None:
        """Создать пустой сборщик."""
        self._lock = threading.Lock()
        self._by_key: dict[tuple[str, str], SignalMetrics] = {}

    def _slot(self, protocol: str, signal: str) -> SignalMetrics:
        """Взять (или создать) ячейку метрик; вызывать под замком."""
        key = (str(protocol), signal)
        metric = self._by_key.get(key)
        if metric is None:
            metric = SignalMetrics()
            self._by_key[key] = metric
        return metric

    def record_sent(self, protocol: str, signal: str) -> None:
        """Учесть отправку сообщения.

        Args:
            protocol: Протокол канала.
            signal: Имя сигнала.
        """
        with self._lock:
            self._slot(protocol, signal).sent += 1

    def record_received(
        self,
        protocol: str,
        signal: str,
        *,
        age_ns: int | None = None,
        queue_ns: int | None = None,
        handler_ns: int | None = None,
        lateness_ns: int | None = None,
    ) -> None:
        """Учесть доставку сообщения получателю.

        Args:
            protocol: Протокол канала.
            signal: Имя сигнала.
            age_ns: ``t_sent − t_created``; ``None`` — метки нет.
            queue_ns: ``t_slot − t_sent``; ``None`` — очереди не было/нет метки.
            handler_ns: ``t_done − t_slot``; ``None`` — доставка queued, время
                обработчика не измерено.
            lateness_ns: ``t_slot − t_due``; ``None`` — срока у сообщения не
                было. Положительное значение — доставка позже срока (идёт в
                счётчик ``late`` и в гистограмму опозданий), отрицательное —
                пришло раньше и в опоздания не попадает.
        """
        with self._lock:
            metric = self._slot(protocol, signal)
            metric.received += 1
            if age_ns is not None:
                metric.age.add_ns(age_ns)
            if queue_ns is not None:
                metric.queue.add_ns(queue_ns)
            if handler_ns is not None:
                metric.handler.add_ns(handler_ns)
            if lateness_ns is not None:
                metric.due_count += 1
                if lateness_ns > 0:
                    metric.late += 1
                    metric.lateness.add_ns(lateness_ns)

    def rows(self) -> list[dict[str, str]]:
        """Снять снимок метрик строками CSV (сортировка — протокол, сигнал).

        Returns:
            Список словарей по колонкам ``CSV_COLUMNS``.
        """
        with self._lock:
            items = sorted(self._by_key.items())
            return [
                metric.row(protocol, signal) for (protocol, signal), metric in items
            ]

    def unreceived(self) -> list[str]:
        """Пары (протокол, сигнал), чьи отправки не дошли ни до кого.

        Returns:
            Список строк вида ``"protocol:signal"``.
        """
        with self._lock:
            return [
                f"{protocol}:{signal}"
                for (protocol, signal), metric in sorted(self._by_key.items())
                if metric.sent_without_receipt
            ]

    def reset(self) -> None:
        """Сбросить накопленные метрики."""
        with self._lock:
            self._by_key.clear()

    def export_csv(self, path: str | Path) -> Path:
        """Записать снимок метрик в CSV.

        Args:
            path: Путь файла; каталог должен существовать.

        Returns:
            Путь, в который записан файл.
        """
        target = Path(path)
        rows = self.rows()
        with target.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(CSV_COLUMNS))
            writer.writeheader()
            writer.writerows(rows)
        return target


#: Процессный сборщик метрик каналов.
METRICS = ChannelMetrics()


def record_sent(protocol: str, signal: str) -> None:
    """Учесть отправку в процессном сборщике (короткий путь для ``send``)."""
    METRICS.record_sent(protocol, signal)


def record_received(
    protocol: str,
    signal: str,
    *,
    age_ns: int | None = None,
    queue_ns: int | None = None,
    handler_ns: int | None = None,
    lateness_ns: int | None = None,
) -> None:
    """Учесть доставку в процессном сборщике (короткий путь для трамплина)."""
    METRICS.record_received(
        protocol,
        signal,
        age_ns=age_ns,
        queue_ns=queue_ns,
        handler_ns=handler_ns,
        lateness_ns=lateness_ns,
    )


def export_csv(path: str | Path) -> Path:
    """Выгрузить метрики процессного сборщика в CSV."""
    return METRICS.export_csv(path)


def timestamped_csv_path(
    directory: str | Path, *, prefix: str = "channel-metrics"
) -> Path:
    """Построить имя CSV-файла с отметкой времени.

    Args:
        directory: Каталог для файла.
        prefix: Префикс имени файла.

    Returns:
        Путь ``<directory>/<prefix>-YYYYmmdd-HHMMSS.csv``.
    """
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return Path(directory) / f"{prefix}-{stamp}.csv"


__all__ = [
    "CSV_COLUMNS",
    "HISTOGRAM_BOUNDS_MS",
    "METRICS",
    "ChannelMetrics",
    "DurationHistogram",
    "HistogramStats",
    "SignalMetrics",
    "export_csv",
    "record_received",
    "record_sent",
    "timestamped_csv_path",
]
