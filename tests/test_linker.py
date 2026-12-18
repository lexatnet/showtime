import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.channel.base import (
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
    ExceptionUnknownChannel,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.host import HostChannel
from app.lib.dto.connection.config import ConnectionConfig
from app.lib.dto.connection.protocol import Protocol
from app.lib.host.linker import (
    ExceptionInvalidConnection,
    Link,
    Linker,
    LinkStatus,
    protocol_to_channels_map,
)


class _HostStub(QObject):
    def __init__(self):
        super().__init__()
        self.setObjectName("core-host")

    def connect_channel(self, role, channel):
        pass


class _FakeComponent(QObject):
    def __init__(self, name):
        super().__init__()
        self.setObjectName(name)

    def connect_channel(self, role, channel):
        pass


class _FakeComponents:
    def __init__(self, comps):
        self._by_name = {c.objectName(): c for c in comps}

    def __iter__(self):
        return iter(self._by_name.values())

    def get_by_name(self, name):
        return self._by_name[name]


class _TargetOnlyComponent(_FakeComponent):
    """Компонент, принимающий любой канал только как приёмник."""

    def connect_channel(self, role, channel):
        if isinstance(channel, HostChannel):
            return
        if role is not ConnectionRole.TARGET:
            raise ExceptionConnectTargetAsSource(channel)


class _SourceOnlyComponent(_FakeComponent):
    """Компонент, принимающий любой канал только как источник."""

    def connect_channel(self, role, channel):
        if isinstance(channel, HostChannel):
            return
        if role is not ConnectionRole.SOURCE:
            raise ExceptionConnectSourceAsTarget(channel)


class _NoChannelsComponent(_FakeComponent):
    """Компонент без каналов протоколов (только HOST)."""

    def connect_channel(self, role, channel):
        if isinstance(channel, HostChannel):
            return
        raise ExceptionUnknownChannel(channel)


def _components(*names):
    return _FakeComponents([_FakeComponent(n) for n in names])


def test_host_link_per_component():
    host = _HostStub()
    comps = _components("a", "b", "c")
    linker = Linker(host=host, components=comps, connections=[])
    host_links = [lnk for lnk in linker._links if lnk.protocol is Protocol.HOST]
    assert len(host_links) == 3
    assert all(lnk.status is LinkStatus.IDLE for lnk in host_links)
    assert [lnk.target.objectName() for lnk in host_links] == ["a", "b", "c"]
    assert all(lnk.source is host for lnk in host_links)


def test_cartesian_expansion_protocols_sources_targets():
    host = _HostStub()
    comps = _components("ui", "stream", "meta")
    connections = [
        ConnectionConfig(
            protocols=[Protocol.SLIDES_STREAM_CONTROL, Protocol.BEATS_STREAM],
            sources=["ui"],
            targets=["stream", "meta"],
        )
    ]
    linker = Linker(host=host, components=comps, connections=connections)
    cfg_links = [lnk for lnk in linker._links if lnk.protocol is not Protocol.HOST]
    assert len(cfg_links) == 2 * 1 * 2 == 4


def test_connect_sets_status_connected_and_creates_channel(qapp):
    host = _HostStub()
    comps = _components("ui", "stream")
    connections = [
        ConnectionConfig(
            protocols=[Protocol.SLIDES_STREAM_CONTROL],
            sources=["ui"],
            targets=["stream"],
        )
    ]
    linker = Linker(host=host, components=comps, connections=connections)
    host.setParent(qapp)
    linker.linking()
    link = linker._links[-1]
    assert link.status is LinkStatus.CONNECTED


def test_connect_creates_child_channel_on_host(qapp):
    host = _HostStub()
    host.setParent(qapp)
    comps = _components("ui", "stream")
    connections = [
        ConnectionConfig(
            protocols=[Protocol.SLIDES_STREAM_CONTROL],
            sources=["ui"],
            targets=["stream"],
        )
    ]
    Linker(host=host, components=comps, connections=connections).linking()
    from app.lib.channel.slides_stream_control import SlidesStreamControlChannel

    children = host.findChildren(SlidesStreamControlChannel)
    assert len(children) == 1


def test_connecting_twice_creates_two_channels(qapp):
    host = _HostStub()
    host.setParent(qapp)
    comps = _components("ui", "stream")
    connections = [
        ConnectionConfig(
            protocols=[Protocol.SLIDES_STREAM_CONTROL],
            sources=["ui"],
            targets=["stream"],
        )
    ]
    linker = Linker(host=host, components=comps, connections=connections)
    linker.linking()
    linker.linking()
    from app.lib.channel.slides_stream_control import SlidesStreamControlChannel

    assert len(host.findChildren(SlidesStreamControlChannel)) == 2


def test_get_by_name_missing_raises_keyerror():
    comps = _components("a")
    with pytest.raises(KeyError):
        comps.get_by_name("nope")


def test_channel_name_format_host_protocol_source_target(qapp):
    host = _HostStub()
    host.setParent(qapp)
    comps = _components("ui", "stream")
    connections = [
        ConnectionConfig(
            protocols=[Protocol.SLIDES_STREAM_CONTROL],
            sources=["ui"],
            targets=["stream"],
        )
    ]
    Linker(host=host, components=comps, connections=connections).linking()
    from app.lib.channel.slides_stream_control import SlidesStreamControlChannel

    ch = host.findChildren(SlidesStreamControlChannel)[0]
    assert ch.objectName() == "core-host/slides_stream_control/ui-stream"


def _linker_with(qapp, host, comps, connections):
    host.setParent(qapp)
    return Linker(host=host, components=comps, connections=connections)


def test_invalid_connection_names_entry_protocol_and_fix(qapp):
    """Перевёрнутый линк: ошибка называет запись connections и правку.

    END STATE: вместо «канал не готов» пользователь видит адрес записи,
    протокол, направление и что переставить местами.
    """
    host = _HostStub()
    comps = _FakeComponents(
        [_TargetOnlyComponent("main-audio-stream"), _FakeComponent("main-ui")]
    )
    linker = _linker_with(
        qapp,
        host,
        comps,
        [
            ConnectionConfig(
                protocols=[Protocol.AUDIO_CONTROL],
                sources=["main-audio-stream"],
                targets=["main-ui"],
            )
        ],
    )
    with pytest.raises(ExceptionInvalidConnection) as exc:
        linker.linking()
    message = str(exc.value)
    assert "connections[0] (audio_control): main-audio-stream -> main-ui" in message
    assert "'main-audio-stream' is target-only" in message
    assert "move it from sources to targets" in message


def test_invalid_connection_index_points_to_offending_entry(qapp):
    """Номер записи в ошибке — та самая connections[i], а не первая."""
    host = _HostStub()
    comps = _FakeComponents(
        [
            _FakeComponent("ui"),
            _FakeComponent("stream"),
            _TargetOnlyComponent("audio"),
        ]
    )
    linker = _linker_with(
        qapp,
        host,
        comps,
        [
            ConnectionConfig(
                protocols=[Protocol.SLIDES_STREAM_CONTROL],
                sources=["ui"],
                targets=["stream"],
            ),
            ConnectionConfig(
                protocols=[Protocol.AUDIO_CONTROL],
                sources=["audio"],
                targets=["ui"],
            ),
        ],
    )
    with pytest.raises(ExceptionInvalidConnection) as exc:
        linker.linking()
    assert "connections[1]" in str(exc.value)


def test_invalid_connection_for_source_only_target(qapp):
    """Компонент-источник в targets: ошибка указывает перенести в sources."""
    host = _HostStub()
    comps = _FakeComponents(
        [_FakeComponent("main-metadata"), _SourceOnlyComponent("main-ui")]
    )
    linker = _linker_with(
        qapp,
        host,
        comps,
        [
            ConnectionConfig(
                protocols=[Protocol.METADATA_CONTROL],
                sources=["main-metadata"],
                targets=["main-ui"],
            )
        ],
    )
    with pytest.raises(ExceptionInvalidConnection) as exc:
        linker.linking()
    message = str(exc.value)
    assert "'main-ui' is source-only" in message
    assert "move it from targets to sources" in message


def test_invalid_connection_for_unsupported_protocol(qapp):
    """Протокол, которого у компонентов нет: ошибка предлагает убрать его."""
    host = _HostStub()
    comps = _FakeComponents([_NoChannelsComponent("a"), _FakeComponent("b")])
    linker = _linker_with(
        qapp,
        host,
        comps,
        [
            ConnectionConfig(
                protocols=[Protocol.AUDIO_CONTROL],
                sources=["a"],
                targets=["b"],
            )
        ],
    )
    with pytest.raises(ExceptionInvalidConnection) as exc:
        linker.linking()
    assert "not supported by these components" in str(exc.value)
