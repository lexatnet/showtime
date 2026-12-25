"""Конверт сообщения канала: payload и метки монотонного времени.

Единая шкала времени процесса — ``time.monotonic_ns()``: у ``QElapsedTimer``
свой якорь у каждого объекта, сравнивать показания разных якорей нельзя.
Метки нужны для наблюдаемости (диагностика задержек), поведение каналов от
них не зависит; срок ``t_due_ns`` соблюдают только timing-протоколы.

Метки:

- ``t_created_ns`` — момент рождения события у источника (хук, декод,
  вычисление бита); ставит компонент, знающий, когда событие произошло.
- ``t_sent_ns`` — момент отправки: ставит единственная воронка
  ``BaseComponent.send``, а не вызывающий код, иначе часть каналов останется
  без метки.
- ``t_due_ns`` — момент, к которому событие обязано случиться у получателя;
  в control/status-каналах всегда ``None``.

Конверт ходит только по каналам-линкам; канал компонента (и, значит, слоты
компонента) видит развёрнутый payload — см. ``BaseChannel._connect_peer``.
Сигналы без payload (запросы ``signal_get_state``, ``signal_exit``) конверта
не несут: у них нет полезной нагрузки, а «возраст» события тождественно ноль.
"""

import time
from dataclasses import dataclass
from typing import Any


def now_ns() -> int:
    """Текущее монотонное время процесса в наносекундах.

    Returns:
        Показание ``time.monotonic_ns()``.
    """
    return time.monotonic_ns()


@dataclass(frozen=True, slots=True)
class MessageEnvelope:
    """Конверт одного сообщения канала.

    Attributes:
        payload: Полезная нагрузка сигнала (``None`` у сигналов без payload).
        t_created_ns: Монотонное время рождения события.
        t_sent_ns: Монотонное время отправки (ставит ``BaseComponent.send``).
        t_due_ns: Срок события у получателя; ``None`` — срока нет.
    """

    payload: Any
    t_created_ns: int
    t_sent_ns: int
    t_due_ns: int | None = None


def wrap(
    payload: Any = None,
    *,
    t_created_ns: int | None = None,
    t_sent_ns: int | None = None,
    t_due_ns: int | None = None,
) -> MessageEnvelope:
    """Собрать конверт вокруг payload, заполнив отсутствующие метки «сейчас».

    Args:
        payload: Полезная нагрузка сигнала.
        t_created_ns: Время рождения события; ``None`` — считать текущим
            (события, которые компонент не датировал).
        t_sent_ns: Время отправки; ``None`` — текущее монотонное время.
        t_due_ns: Срок события у получателя.

    Returns:
        Готовый ``MessageEnvelope``.
    """
    if t_sent_ns is None:
        t_sent_ns = now_ns()
    if t_created_ns is None:
        t_created_ns = t_sent_ns
    return MessageEnvelope(
        payload=payload,
        t_created_ns=t_created_ns,
        t_sent_ns=t_sent_ns,
        t_due_ns=t_due_ns,
    )


def unwrap(value: Any) -> Any:
    """Достать payload из конверта; не-конверт вернуть как есть.

    Толерантность нужна тестам и прямым emit: если по каналу пришёл голый
    payload (``signal.emit(state)`` вместо ``send``), доставка не должна
    ломаться.

    Args:
        value: Конверт или сам payload.

    Returns:
        Payload сообщения.
    """
    if isinstance(value, MessageEnvelope):
        return value.payload
    return value


__all__ = ["MessageEnvelope", "now_ns", "unwrap", "wrap"]
