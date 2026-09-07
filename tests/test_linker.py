import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.dto.connection.config import ConnectionConfig
from app.lib.dto.connection.protocol import Protocol
from app.lib.host.linker import Link, Linker, LinkStatus, protocol_to_channels_map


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
