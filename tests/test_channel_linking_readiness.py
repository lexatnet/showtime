"""Тесты контракта готовности каналов (linking_complete / BaseComponent.send)."""

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QObject

from app.lib.channel.base import BaseChannel
from app.lib.channel.metadata_control import (
    AllTagsResponse,
    MetadataControlChannel,
)
from app.lib.component.ui.main.component import MainUIComponent
from app.lib.dto.component.ui.main.config import MainUIComponentConfig
from app.lib.dto.connection.envelope import unwrap


@pytest.fixture
def channel(qapp):
    return MetadataControlChannel(parent=qapp, objectName="link")


@pytest.fixture
def ui(qapp):
    return MainUIComponent(
        parent=None,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )


def test_channel_starts_not_ready(channel):
    """Новый канал не готов: линковка ещё не завершена."""
    assert channel.linking_complete is False


def test_mark_linking_complete(channel):
    """mark_linking_complete переводит канал в готовое состояние."""
    channel.mark_linking_complete()
    assert channel.linking_complete is True


def test_send_before_linking_raises(qapp, channel, caplog):
    """Ранний send падает с ExceptionChannelNotReady (сигнал был бы потерян)."""
    from app.lib.channel.base import ExceptionChannelNotReady

    ui = MainUIComponent(
        parent=qapp,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    received: list[AllTagsResponse] = []
    channel.signal_all_tags.connect(received.append)

    with caplog.at_level("ERROR"):
        with pytest.raises(ExceptionChannelNotReady) as exc:
            ui.send(
                channel,
                channel.signal_all_tags,
                AllTagsResponse(tags=["x"]),
            )

    assert received == []  # сигнал не отправлен
    assert channel.objectName() in str(exc.value)
    assert "signal_all_tags" in str(exc.value)
    assert "premature send" in caplog.text  # контекст в логе


def test_send_after_linking_delivers(qapp, channel, caplog):
    """После mark_linking_complete send доставляет сигнал получателям."""
    ui = MainUIComponent(
        parent=qapp,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    received: list[AllTagsResponse] = []
    channel.signal_all_tags.connect(lambda env: received.append(unwrap(env)))
    channel.mark_linking_complete()

    with caplog.at_level("WARNING"):
        ui.send(channel, channel.signal_all_tags, AllTagsResponse(tags=["x"]))

    assert len(received) == 1
    assert received[0].tags == ["x"]
    assert "premature" not in caplog.text


def test_linker_marks_all_channels_ready(qapp):
    """Linker.linking() помечает все созданные каналы готовыми."""
    from app.lib.dto.connection.config import ConnectionConfig
    from app.lib.dto.connection.protocol import Protocol
    from app.lib.host.linker import Linker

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

    host = _HostStub()
    comps = _FakeComponents([_FakeComponent("a"), _FakeComponent("b")])
    linker = Linker(
        host=host,
        components=comps,
        connections=[
            ConnectionConfig(
                protocols=[Protocol.BEATS_STREAM],
                sources=["a"],
                targets=["b"],
            )
        ],
    )
    host_linker_channels = linker._channels
    assert host_linker_channels == []  # до линковки каналов нет

    linker.linking()
    # 2 HOST-линка + 1 BEATS_STREAM = 3 канала, все готовые
    assert len(linker._channels) == 3
    assert all(c.linking_complete for c in linker._channels)
