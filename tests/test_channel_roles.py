"""Карта ролей компонентов по протоколам (channel/roles)."""

from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.roles import PROTOCOL_ROLES, protocol_role, protocols_for_link
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.connection.protocol import Protocol

SOURCE = ConnectionRole.SOURCE
TARGET = ConnectionRole.TARGET


def test_every_component_type_has_declared_roles():
    """Новый тип компонента без ролей — ошибка: схема не сможет его проверить."""
    assert set(PROTOCOL_ROLES) == set(ComponentType) - {ComponentType.CORE}


def test_host_protocol_not_in_roles():
    """HOST-линки строит Линкер сам; в connections их писать нельзя."""
    assert all(Protocol.HOST not in roles for roles in PROTOCOL_ROLES.values())


def test_ui_to_audio_stream_protocols():
    """UI -> audio_stream: контроль и общий beats_stream_control."""
    assert protocols_for_link(ComponentType.UI_MAIN, ComponentType.AUDIO_STREAM) == [
        Protocol.BEATS_STREAM_CONTROL,
        Protocol.AUDIO_CONTROL,
    ]


def test_audio_stream_to_ui_protocols():
    """audio_stream -> UI: только поток битов, контроля в эту сторону нет."""
    assert protocols_for_link(ComponentType.AUDIO_STREAM, ComponentType.UI_MAIN) == [
        Protocol.BEATS_STREAM
    ]


def test_audio_control_role_is_target():
    """audio_control: ui — источник, audio_stream — приёмник."""
    assert (
        protocol_role(ComponentType.AUDIO_STREAM, Protocol.AUDIO_CONTROL) is TARGET
    )
    assert protocol_role(ComponentType.UI_MAIN, Protocol.AUDIO_CONTROL) is SOURCE


def test_audio_clock_role_is_source_to_timeline():
    """audio_clock: audio_stream — источник, таймлайн — приёмник."""
    assert protocol_role(ComponentType.AUDIO_STREAM, Protocol.AUDIO_CLOCK) is SOURCE
    assert protocol_role(
        ComponentType.BEATS_STREAM_TIMELINE, Protocol.AUDIO_CLOCK
    ) is TARGET
    assert protocols_for_link(
        ComponentType.AUDIO_STREAM, ComponentType.BEATS_STREAM_TIMELINE
    ) == [Protocol.AUDIO_CLOCK]
    # UI измерение не получает: audio_clock идёт только в таймлайн
    assert protocol_role(ComponentType.UI_MAIN, Protocol.AUDIO_CLOCK) is None


def test_roles_accept_raw_config_strings():
    """Схема и редактор работают с сырыми строками конфига."""
    assert protocol_role("ui_main", "audio_control") is SOURCE
    assert protocol_role("audio_stream", "audio_control") is TARGET


def test_unknown_type_or_protocol_returns_none():
    assert protocol_role("nope", Protocol.AUDIO_CONTROL) is None
    assert protocol_role(ComponentType.UI_MAIN, "nope") is None
    assert protocols_for_link("nope", ComponentType.UI_MAIN) == []


def test_slides_chain_protocols():
    assert protocols_for_link(
        ComponentType.SLIDES_SOURCE_FOLDER, ComponentType.SLIDES_STREAM
    ) == [Protocol.SLIDES_SOURCE]
    assert protocols_for_link(
        ComponentType.SLIDES_STREAM, ComponentType.UI_MAIN
    ) == [Protocol.SLIDES_STREAM]
    assert protocols_for_link(
        ComponentType.UI_MAIN, ComponentType.SLIDES_STREAM
    ) == [Protocol.SLIDES_STREAM_CONTROL]


def test_monitor_is_target_only():
    """Монитор ничего не порождает: из него не выходит ни один протокол."""
    for target_type in PROTOCOL_ROLES:
        assert (
            protocols_for_link(ComponentType.MONITOR_LOGGER, target_type) == []
        ), f"monitor -> {target_type} не должен нести протоколов"
