"""Роли компонентов по протоколам — единственный источник истины.

Роль компонента в линке задаёт не конфиг, а класс компонента
(``connect_channel``): ``audio_stream`` всегда приёмник ``audio_control``,
``ui_main`` — источник. Здесь та же карта в декларативном виде, чтобы ею
могли пользоваться не только компоненты:

- схема конфига (``ConfigDataSchema``) проверяет направление записей
  ``connections`` при load — кривой конфиг падает с путём
  ``connections[i].protocols.<protocol>``, а не на ``Host.run``;
- редактор схемы оставляет в диалоге связи только протоколы, допустимые
  для пары и направления;
- ``tests/test_components_role_contract.py`` сверяет карту с поведением
  компонентов, чтобы она не разъехалась с ``connect_channel``.

Протокол ``HOST`` сюда не входит: HOST-линки Линкер строит сам на каждый
компонент, в ``connections`` их писать нельзя.
"""

from app.lib.channel.connection_role import ConnectionRole
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.connection.protocol import Protocol

SOURCE = ConnectionRole.SOURCE
TARGET = ConnectionRole.TARGET

PROTOCOL_ROLES: dict[ComponentType, dict[Protocol, ConnectionRole]] = {
    ComponentType.UI_MAIN: {
        Protocol.BEATS_STREAM: TARGET,
        Protocol.BEATS_STREAM_CONTROL: SOURCE,
        Protocol.BEATS_STREAM_TIMELINE_CONTROL: SOURCE,
        Protocol.SLIDES_STREAM: TARGET,
        Protocol.SLIDES_STREAM_CONTROL: SOURCE,
        Protocol.METADATA_CONTROL: SOURCE,
        Protocol.AUDIO_CONTROL: SOURCE,
    },
    ComponentType.SLIDES_STREAM: {
        Protocol.BEATS_STREAM: TARGET,
        Protocol.SLIDES_SOURCE: TARGET,
        Protocol.SLIDES_STREAM: SOURCE,
        Protocol.SLIDES_STREAM_CONTROL: TARGET,
        Protocol.METADATA_CONTROL: SOURCE,
    },
    ComponentType.SLIDES_SOURCE_FOLDER: {
        Protocol.SLIDES_SOURCE: SOURCE,
    },
    ComponentType.METADATA_JSON: {
        Protocol.METADATA_CONTROL: TARGET,
    },
    ComponentType.BEATS_STREAM_TIMELINE: {
        Protocol.BEATS_STREAM: SOURCE,
        Protocol.BEATS_STREAM_CONTROL: TARGET,
        Protocol.BEATS_STREAM_TIMELINE_CONTROL: TARGET,
        Protocol.AUDIO_CLOCK: TARGET,
    },
    ComponentType.AUDIO_STREAM: {
        Protocol.BEATS_STREAM: SOURCE,
        Protocol.BEATS_STREAM_CONTROL: TARGET,
        Protocol.AUDIO_CONTROL: TARGET,
        Protocol.AUDIO_CLOCK: SOURCE,
    },
    ComponentType.MONITOR_LOGGER: {
        Protocol.BEATS_STREAM: TARGET,
        Protocol.SLIDES_SOURCE: TARGET,
        Protocol.SLIDES_STREAM: TARGET,
        Protocol.SLIDES_STREAM_CONTROL: TARGET,
    },
}


def protocol_role(
    component_type: ComponentType | str, protocol: Protocol | str
) -> ConnectionRole | None:
    """Роль компонента по протоколу или None, если протокол не поддержан.

    Принимает и enum, и строки из сырого конфига/модели редактора;
    неизвестный тип компонента или протокол — None (не ValueError):
    вызывающий код решает, ошибка это или просто «связи нет».
    """
    try:
        ctype = ComponentType(str(component_type))
        proto = Protocol(str(protocol))
    except ValueError:
        return None
    return PROTOCOL_ROLES.get(ctype, {}).get(proto)


def protocols_for_link(
    source_type: ComponentType | str, target_type: ComponentType | str
) -> list[Protocol]:
    """Протоколы, которые пара source -> target может нести в этом направлении."""
    return [
        protocol
        for protocol in Protocol
        if protocol is not Protocol.HOST
        and protocol_role(source_type, protocol) is SOURCE
        and protocol_role(target_type, protocol) is TARGET
    ]


__all__ = [
    "PROTOCOL_ROLES",
    "protocol_role",
    "protocols_for_link",
]
