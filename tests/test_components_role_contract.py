import pytest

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

SOURCE = ConnectionRole.SOURCE
TARGET = ConnectionRole.TARGET

_CHANNELS = {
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
    return BaseSlidesStreamComponent(parent=qapp, config=cfg)


def _beats_component(qapp):
    cfg = TimelineBeatsStreamComponentConfig(
        type=ComponentType.BEATS_STREAM_TIMELINE,
        name="beats",
        bpm=120.0,
        patterns={},
        flow=[],
        hooks={},
    )
    return TimelineBeatsStreamComponent(parent=qapp, config=cfg)


def _audio_stream_component(qapp):
    cfg = AudioStreamComponentConfig(
        type=ComponentType.AUDIO_STREAM, name="audio", source="synth"
    )
    return AudioStreamComponent(parent=qapp, config=cfg)


def _slides_source_component(qapp):
    cfg = FolderSlidesSourceComponentConfig(
        type=ComponentType.SLIDES_SOURCE_FOLDER,
        name="src",
        path="/nonexistent",
        slides_extensions=[],
        hooks={},
    )
    return FolderSlidesSourceComponent(parent=qapp, config=cfg)


def _monitor_component(qapp):
    cfg = BaseMonitorComponentConfig(type=ComponentType.MONITOR_LOGGER, name="mon")
    return LoggerMonitorComponent(parent=qapp, config=cfg)


def _metadata_component(qapp, tmp_path):
    cfg = JsonMetadataComponentConfig(
        type=ComponentType.METADATA_JSON,
        name="meta",
        path=str(tmp_path / "meta.json"),
    )
    return JsonMetadataComponent(parent=qapp, config=cfg)


def _accepts(comp, proto_role_pairs):
    for proto, role in proto_role_pairs:
        comp.connect_channel(role, _make_channel(proto))


def test_slides_stream_accepts_expected_roles(qapp):
    comp = _slides_stream_component(qapp)
    _accepts(comp, [
        ("beats_stream", TARGET),
        ("slides_source", TARGET),
        ("slides_stream", SOURCE),
        ("slides_stream_control", TARGET),
        ("metadata_control", SOURCE),
    ])


def test_beats_stream_accepts_expected_roles(qapp):
    comp = _beats_component(qapp)
    _accepts(comp, [
        ("beats_stream", SOURCE),
        ("beats_stream_control", TARGET),
        ("beats_stream_timeline_control", TARGET),
    ])


def test_audio_stream_accepts_expected_roles(qapp):
    comp = _audio_stream_component(qapp)
    _accepts(comp, [
        ("beats_stream", SOURCE),
        ("beats_stream_control", TARGET),
        ("audio_control", TARGET),
    ])


def test_audio_stream_wrong_source_role_raises(qapp):
    comp = _audio_stream_component(qapp)
    with pytest.raises(ExceptionConnectTargetAsSource):
        comp.connect_channel(SOURCE, _make_channel("audio_control"))


def test_slides_source_accepts_source_role(qapp):
    comp = _slides_source_component(qapp)
    _accepts(comp, [("slides_source", SOURCE)])


def test_monitor_accepts_all_target(qapp):
    comp = _monitor_component(qapp)
    _accepts(comp, [
        ("beats_stream", TARGET),
        ("slides_source", TARGET),
        ("slides_stream", TARGET),
        ("slides_stream_control", TARGET),
    ])


def test_metadata_provider_is_target(qapp, tmp_path):
    comp = _metadata_component(qapp, tmp_path)
    _accepts(comp, [("metadata_control", TARGET)])


def test_slides_stream_wrong_source_role_raises(qapp):
    comp = _slides_stream_component(qapp)
    with pytest.raises(ExceptionConnectTargetAsSource):
        comp.connect_channel(SOURCE, _make_channel("slides_source"))


def test_metadata_wrong_source_role_raises(qapp, tmp_path):
    comp = _metadata_component(qapp, tmp_path)
    with pytest.raises(ExceptionConnectTargetAsSource):
        comp.connect_channel(SOURCE, _make_channel("metadata_control"))


def test_beats_stream_wrong_target_role_raises(qapp):
    comp = _beats_component(qapp)
    with pytest.raises(ExceptionConnectSourceAsTarget):
        comp.connect_channel(TARGET, _make_channel("beats_stream"))


def test_monitor_wrong_source_role_raises(qapp):
    comp = _monitor_component(qapp)
    with pytest.raises(ExceptionConnectTargetAsSource):
        comp.connect_channel(SOURCE, _make_channel("beats_stream"))


def test_component_host_channel_raises_on_source_role(qapp):
    comp = _monitor_component(qapp)
    host_link = HostChannel(parent=qapp, objectName="host-link")
    with pytest.raises(ExceptionConnectSourceAsTarget):
        comp.connect_channel(SOURCE, host_link)
