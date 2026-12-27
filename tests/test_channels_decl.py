from enum import Enum

import pytest

from app.lib.channel.audio_clock import AudioClockChannel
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
        (Protocol.AUDIO_CLOCK, AudioClockChannel),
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


def test_beats_stream_s2t_signals():
    assert _decl(BeatsStreamChannel) == {
        "signal_beat": S2T,
        "signal_phase_feedback": S2T,
    }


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


# --- контракт payload_type ---------------------------------------------------
#
# Сигналы объявлены Signal(object) (по каналу ходят и конверт, и развёрнутый
# payload), поэтому Qt тип не проверяет. Тип объявляется в SignalDecl и
# сверяется здесь: объявлен у каждого payload-сигнала и совпадает с тем, что
# реально отдаёт трамплин доставки на сквозной связке каналов.


def _all_channel_classes():
    """Все классы каналов из карты протоколов (без дублей), по алфавиту."""
    return sorted(set(protocol_to_channels_map.values()), key=lambda cls: cls.__name__)


def _sample_payload(payload_type):
    """Экземпляр объявленного типа без вызова конструктора предметного DTO.

    ``object.__new__`` даёт настоящий экземпляр класса (для isinstance этого
    достаточно) и не требует знать обязательные поля каждого DTO. Примитивы
    и перечисления так не создать — берём их собственные «пустые» значения.
    """
    if issubclass(payload_type, Enum):
        return next(iter(payload_type))
    try:
        return object.__new__(payload_type)
    except TypeError:
        return payload_type()


@pytest.mark.parametrize("channel_cls", _all_channel_classes(), ids=lambda cls: cls.__name__)
def test_payload_type_declared(channel_cls):
    """У payload-сигнала тип объявлен; у сигнала без payload типа нет."""
    for decl in channel_cls.signal_decl:
        if decl.payload:
            assert isinstance(decl.payload_type, type), (
                f"{channel_cls.__name__}.{decl.name}: payload без payload_type"
            )
        else:
            assert decl.payload_type is None, (
                f"{channel_cls.__name__}.{decl.name}: тип у сигнала без payload"
            )


@pytest.mark.parametrize("channel_cls", _all_channel_classes(), ids=lambda cls: cls.__name__)
def test_delivered_payload_matches_declared_type(qapp, channel_cls):
    """Трамплин доставки отдаёт получателю объект объявленного типа.

    Сквозная связка: канал-источник → линк → канал-приёмник; эмитим пробный
    payload на стороне источника сигнала (по его направлению) и читаем на
    стороне получателя.
    """
    link = channel_cls(parent=None, objectName="link")
    source = channel_cls(parent=None, objectName="source-end")
    target = channel_cls(parent=None, objectName="target-end")
    link.connect_source_channel(source)
    link.connect_target_channel(target)

    for decl in channel_cls.signal_decl:
        if not decl.payload:
            continue
        sample = _sample_payload(decl.payload_type)
        received = []
        if decl.direction is S2T:
            sender, receiver = source, target
        else:
            sender, receiver = target, source
        getattr(receiver, decl.name).connect(received.append)

        getattr(sender, decl.name).emit(sample)

        assert received == [sample], (
            f"{channel_cls.__name__}.{decl.name}: сигнал не дошёл до получателя"
        )
        assert received[0] is sample, (
            f"{channel_cls.__name__}.{decl.name}: доставлен не тот объект"
        )
        assert isinstance(received[0], decl.payload_type)
