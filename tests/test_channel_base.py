import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject, Signal

from app.lib.channel.base import (
    BaseChannel,
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
    SignalDecl,
    SignalDirection,
)
from app.lib.dto.connection.protocol import Protocol


class S2TSignal(QObject):
    sig = Signal(int)


class T2SSignal(QObject):
    sig = Signal(int)


class ProbeChannel(BaseChannel["ProbeChannel"]):
    s2t = Signal(int)
    t2s = Signal(int)

    signal_decl = [
        SignalDecl("s2t", SignalDirection.SOURCE_TO_TARGET),
        SignalDecl("t2s", SignalDirection.TARGET_TO_SOURCE),
    ]

    def __init__(self, parent=None, objectName="probe"):
        super().__init__(parent, objectName=objectName, protocol=Protocol.HOST)


class _Endpoint(QObject):
    s2t = Signal(int)
    t2s = Signal(int)


def _recv_qobject(items):
    recv = QObject()

    def slot(value):
        items.append(value)

    return recv, slot


def test_connect_source_s2t_signal_reaches_link_channel(qapp):
    link = ProbeChannel()
    endpoint = _Endpoint()
    link.connect_source_channel(endpoint)
    got = []
    link.s2t.connect(got.append)
    endpoint.s2t.emit(7)
    assert got == [7]


def test_connect_target_t2s_signal_reaches_link_channel(qapp):
    link = ProbeChannel()
    endpoint = _Endpoint()
    link.connect_target_channel(endpoint)
    got = []
    link.t2s.connect(got.append)
    endpoint.t2s.emit(9)
    assert got == [9]


def test_link_s2t_forwards_to_target_peer(qapp):
    link = ProbeChannel()
    source = _Endpoint()
    target = _Endpoint()
    got = []
    target.s2t.connect(got.append)
    link.connect_source_channel(source)
    link.connect_target_channel(target)
    source.s2t.emit(3)
    assert got == [3]


def test_link_t2s_forwards_to_source_peer(qapp):
    link = ProbeChannel()
    source = _Endpoint()
    target = _Endpoint()
    got = []
    source.t2s.connect(got.append)
    link.connect_source_channel(source)
    link.connect_target_channel(target)
    target.t2s.emit(5)
    assert got == [5]


def test_connect_source_channel_twice_creates_duplicate_connections(qapp):
    link = ProbeChannel()
    endpoint = _Endpoint()
    link.connect_source_channel(endpoint)
    link.connect_source_channel(endpoint)
    got = []
    link.s2t.connect(got.append)
    endpoint.s2t.emit(1)
    assert got == [1, 1]


def test_exception_source_as_target_carries_channel():
    link = ProbeChannel()
    exc = ExceptionConnectSourceAsTarget(channel=link)
    assert exc.channel is link


def test_exception_target_as_source_carries_channel():
    link = ProbeChannel()
    exc = ExceptionConnectTargetAsSource(channel=link)
    assert exc.channel is link
