"""Контракт ролей компонентов: карта channel/roles == connect_channel.

PROTOCOL_ROLES — единственный источник истины для схемы конфига и
редактора, поэтому она обязана совпадать с поведением компонентов: для
каждого объявленного протокола компонент принимает свою роль и падает
нужным классом на противоположной.
"""

import pytest

from app.lib.channel.audio_clock import AudioClockChannel
from app.lib.channel.audio_stream_control import AudioControlChannel
from app.lib.channel.base import (
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
)
from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.beats_stream_control import BeatsStreamControlChannel
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlChannel,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.host import HostChannel
from app.lib.channel.metadata_control import MetadataControlChannel
from app.lib.channel.roles import PROTOCOL_ROLES
from app.lib.channel.slides_source import SlidesSourceChannel
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import SlidesStreamControlChannel
from app.lib.component.audio_stream.component import AudioStreamComponent
from app.lib.component.beats_stream.timeline.component import (
    TimelineBeatsStreamComponent,
)
from app.lib.component.metadata.json.component import JsonMetadataComponent
from app.lib.component.monitor.logger.component import LoggerMonitorComponent
from app.lib.component.slides_source.folder.component import (
    FolderSlidesSourceComponent,
)
from app.lib.component.slides_stream.base.component import BaseSlidesStreamComponent
from app.lib.component.ui.main.component import MainUIComponent
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.dto.component.beats_stream.timeline.config import (
    TimelineBeatsStreamComponentConfig,
)
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.metadata.json.config import JsonMetadataComponentConfig
from app.lib.dto.component.monitor.base.config import BaseMonitorComponentConfig
from app.lib.dto.component.slides_source.folder.config import (
    FolderSlidesSourceComponentConfig,
)
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.component.ui.main.config import MainUIComponentConfig

SOURCE = ConnectionRole.SOURCE
TARGET = ConnectionRole.TARGET

_CHANNELS = {
    "audio_clock": AudioClockChannel,
    "audio_control": AudioControlChannel,
    "beats_stream": BeatsStreamChannel,
    "beats_stream_control": BeatsStreamControlChannel,
    "beats_stream_timeline_control": BeatsStreamTimelineControlChannel,
    "slides_source": SlidesSourceChannel,
    "slides_stream": SlidesStreamChannel,
    "slides_stream_control": SlidesStreamControlChannel,
    "metadata_control": MetadataControlChannel,
}


def _make_channel(name):
    return _CHANNELS[name](parent=None, objectName="link")


def _slides_stream_component(qapp):
    cfg = BaseSlidesStreamComponentConfig(
        type=ComponentType.SLIDES_STREAM, name="stream", hooks={}
    )
    return BaseSlidesStreamComponent(parent=qapp, component_config=cfg)


def _beats_component(qapp):
    cfg = TimelineBeatsStreamComponentConfig(
        type=ComponentType.BEATS_STREAM_TIMELINE,
        name="beats",
        bpm=120.0,
        patterns={},
        flow=[],
        hooks={},
    )
    return TimelineBeatsStreamComponent(parent=qapp, component_config=cfg)


def _audio_stream_component(qapp):
    cfg = AudioStreamComponentConfig(
        type=ComponentType.AUDIO_STREAM, name="audio", source="synth"
    )
    return AudioStreamComponent(parent=qapp, component_config=cfg)


def _slides_source_component(qapp):
    cfg = FolderSlidesSourceComponentConfig(
        type=ComponentType.SLIDES_SOURCE_FOLDER,
        name="src",
        path="/nonexistent",
        slides_extensions=[],
        hooks={},
    )
    return FolderSlidesSourceComponent(parent=qapp, component_config=cfg)


def _monitor_component(qapp):
    cfg = BaseMonitorComponentConfig(type=ComponentType.MONITOR_LOGGER, name="mon")
    return LoggerMonitorComponent(parent=qapp, component_config=cfg)


def _metadata_component(qapp, tmp_path):
    cfg = JsonMetadataComponentConfig(
        type=ComponentType.METADATA_JSON,
        name="meta",
        path=str(tmp_path / "meta.json"),
    )
    return JsonMetadataComponent(parent=qapp, component_config=cfg)


def _ui_component(qapp):
    cfg = MainUIComponentConfig(
        name="ui",
        type=ComponentType.UI_MAIN,
        main_window=None,  # type: ignore[arg-type]
    )
    return MainUIComponent(parent=qapp, component_config=cfg)


_BUILDERS = {
    ComponentType.BEATS_STREAM_TIMELINE: lambda qapp, _tmp: _beats_component(qapp),
    ComponentType.SLIDES_STREAM: lambda qapp, _tmp: _slides_stream_component(qapp),
    ComponentType.SLIDES_SOURCE_FOLDER: lambda qapp, _tmp: _slides_source_component(
        qapp
    ),
    ComponentType.METADATA_JSON: _metadata_component,
    ComponentType.MONITOR_LOGGER: lambda qapp, _tmp: _monitor_component(qapp),
    ComponentType.AUDIO_STREAM: lambda qapp, _tmp: _audio_stream_component(qapp),
    ComponentType.UI_MAIN: lambda qapp, _tmp: _ui_component(qapp),
}


@pytest.mark.parametrize(
    "component_type", list(PROTOCOL_ROLES), ids=[t.value for t in PROTOCOL_ROLES]
)
def test_component_matches_declared_roles(qapp, tmp_path, component_type):
    """Для каждого протокола карты: своя роль принимается, чужая — падает.

    END STATE: карта не может разъехаться с ``connect_channel`` компонента —
    новая роль в компоненте без записи в PROTOCOL_ROLES уронит этот тест,
    а запись в карте без поддержки в компоненте — тоже.
    """
    for protocol, role in PROTOCOL_ROLES[component_type].items():
        opposite = TARGET if role is SOURCE else SOURCE
        expected_error = (
            ExceptionConnectTargetAsSource
            if role is TARGET
            else ExceptionConnectSourceAsTarget
        )
        component = _BUILDERS[component_type](qapp, tmp_path)
        component.connect_channel(role, _make_channel(protocol.value))
        with pytest.raises(expected_error):
            component.connect_channel(opposite, _make_channel(protocol.value))


def test_component_host_channel_raises_on_source_role(qapp):
    comp = _monitor_component(qapp)
    host_link = HostChannel(parent=qapp, objectName="host-link")
    with pytest.raises(ExceptionConnectSourceAsTarget):
        comp.connect_channel(SOURCE, host_link)
