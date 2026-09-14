import pytest

from app.lib.channel.base import SignalDirection
from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.beats_stream_control import BeatsStreamControlChannel
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlChannel,
)
from app.lib.channel.host import HostChannel
from app.lib.channel.metadata_control import MetadataControlChannel
from app.lib.channel.slides_source import SlidesSourceChannel
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import SlidesStreamControlChannel
from app.lib.dto.connection.protocol import Protocol
from app.lib.host.linker import protocol_to_channels_map


def _decl(channel_cls):
    return {d.name: d.direction for d in channel_cls.signal_decl}


S2T = SignalDirection.SOURCE_TO_TARGET
T2S = SignalDirection.TARGET_TO_SOURCE


def test_protocol_to_channels_map_is_exhaustive():
    assert set(protocol_to_channels_map) == set(Protocol)


@pytest.mark.parametrize(
    "protocol,channel_cls",
    [
        (Protocol.HOST, HostChannel),
        (Protocol.BEATS_STREAM, BeatsStreamChannel),
        (Protocol.BEATS_STREAM_CONTROL, BeatsStreamControlChannel),
        (Protocol.BEATS_STREAM_TIMELINE_CONTROL, BeatsStreamTimelineControlChannel),
        (Protocol.SLIDES_SOURCE, SlidesSourceChannel),
        (Protocol.SLIDES_STREAM, SlidesStreamChannel),
        (Protocol.SLIDES_STREAM_CONTROL, SlidesStreamControlChannel),
        (Protocol.METADATA_CONTROL, MetadataControlChannel),
    ],
)
def test_channel_class_matches_protocol(protocol, channel_cls):
    assert protocol_to_channels_map[protocol] is channel_cls
    ch = channel_cls(parent=None, objectName="ch")
    assert ch.protocol is protocol


def test_metadata_control_get_set_are_source_to_target():
    decl = _decl(MetadataControlChannel)
    assert decl["signal_get_metadata"] is S2T
    assert decl["signal_set_metadata"] is S2T
    assert decl["signal_metadata"] is T2S


def test_beats_stream_single_s2t():
    assert _decl(BeatsStreamChannel) == {"signal_beat": S2T}


def test_slides_stream_decl():
    assert _decl(SlidesStreamChannel) == {
        "signal_slide": S2T,
        "signal_prediction": S2T,
    }


def test_slides_source_requests_t2s_answers_s2t():
    decl = _decl(SlidesSourceChannel)
    assert decl["signal_get_state"] is T2S
    assert decl["signal_get_slides"] is T2S
    assert decl["signal_state"] is S2T
    assert decl["signal_slides"] is S2T


def test_host_exit_t2s_connected_s2t():
    decl = _decl(HostChannel)
    assert decl["signal_exit"] is T2S
    assert decl["signal_connected"] is S2T


def test_control_channels_command_s2t_state_t2s():
    for channel_cls in (
        BeatsStreamControlChannel,
        BeatsStreamTimelineControlChannel,
        SlidesStreamControlChannel,
    ):
        decl = _decl(channel_cls)
        assert decl["signal_get_state"] is S2T
        assert decl["signal_action"] is S2T
        assert decl["signal_state"] is T2S
