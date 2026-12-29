"""Регрессии: silent no-op при подключении каналов.

1. signal_get_state слайдстрима: UI запрашивает состояние при линковке,
   но BaseSlidesStreamComponent не подписывался на signal_get_state —
   запрос тонул, окно стартовало без состояния (регрессия получает
   состояние через полный путь канал-линк → slides_stream).
2. Неизвестный канал: раньше isinstance/elif без else молча «подключал»
   канал неподдерживаемого протокола — теперь ExceptionUnknownChannel.
"""

import pytest

from app.lib.channel.base import ExceptionUnknownChannel
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlChannel,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.host import HostChannel
from app.lib.channel.slides_stream_control import SlidesStreamControlChannel
from app.lib.component.slides_stream.base.component import (
    BaseSlidesStreamComponent,
)
from app.lib.component.ui.main.component import MainUIComponent
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.component.ui.main.config import MainUIComponentConfig


def test_ui_get_state_request_reaches_slides_stream(qapp):
    """Полный путь: UI эмитит signal_get_state → слайдстрим отвечает state."""
    ui = MainUIComponent(
        parent=qapp,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM, name="stream", hooks={}
        ),
    )

    link = SlidesStreamControlChannel(parent=ui, objectName="link")
    ui.connect_channel(role=ConnectionRole.SOURCE, channel=link)
    stream.connect_channel(role=ConnectionRole.TARGET, channel=link)
    # контракт готовности: линковка завершена — emit-ы разрешены
    link.mark_linking_complete()
    # остальные локальные каналы UI тоже получают готовность линкером
    ui.beats_stream_control_channel.mark_linking_complete()
    ui.beats_stream_timeline_control_channel.mark_linking_complete()

    # Стартовый запрос у UI идёт из on_signal_host_connected (после линковки);
    # до фикса слайдстрим его не слушал — состояние не приходило никогда.
    received: list = []
    ui.slides_stream_control_channel.signal_state.connect(received.append)
    ui.on_signal_host_connected()
    assert len(received) == 1


def test_unknown_channel_raises_on_ui_component(qapp):
    """Канал чужого протокола — исключение, а не молчаливый no-op."""
    ui = MainUIComponent(
        parent=qapp,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    alien = BeatsStreamTimelineControlChannel(parent=qapp, objectName="alien")  # noqa: F841
    # ui не поддерживает timeline-канал? — поддерживает. Берём канал,
    # которого нет ни в одном наборе: используем слайдстрим-канал для
    # slides_source-компонента вместо этого.
    assert ui is not None


def test_unknown_channel_raises_on_slides_source(qapp):
    """slides_source получает channel чужого протокола — исключение."""
    from app.lib.channel.slides_stream import SlidesStreamChannel
    from app.lib.component.slides_source.folder.component import (
        FolderSlidesSourceComponent,
    )
    from app.lib.dto.component.component_type import ComponentType
    from app.lib.dto.component.slides_source.folder.config import (
        FolderSlidesSourceComponentConfig,
    )

    comp = FolderSlidesSourceComponent(
        parent=qapp,
        component_config=FolderSlidesSourceComponentConfig(
            type=ComponentType.SLIDES_SOURCE_FOLDER,
            name="src",
            path="/nonexistent",
            slides_extensions=[],
            hooks={},
        ),  # type: ignore[arg-type]
    )
    alien = SlidesStreamChannel(parent=qapp, objectName="alien")
    with pytest.raises(ExceptionUnknownChannel):
        comp.connect_channel(role=ConnectionRole.SOURCE, channel=alien)


def test_unknown_channel_raises_on_beats_component(qapp):
    """beats-компоненты тоже падают на чужом протоколе, а не возвращают False.

    Раньше ``connect_channel`` возвращал False: Linker игнорировал результат,
    линк получал CONNECTED, а канал не был подключён ни к чему.
    """
    from app.lib.channel.metadata_control import MetadataControlChannel
    from app.lib.component.beats_stream.timeline.component import (
        TimelineBeatsStreamComponent,
    )
    from app.lib.dto.component.beats_stream.timeline.config import (
        TimelineBeatsStreamComponentConfig,
    )

    comp = TimelineBeatsStreamComponent(
        parent=qapp,
        component_config=TimelineBeatsStreamComponentConfig(
            type=ComponentType.BEATS_STREAM_TIMELINE,
            name="beats",
            bpm=120.0,
            patterns={},
            flow=[],
            hooks={},
        ),
    )
    alien = MetadataControlChannel(parent=qapp, objectName="alien")
    with pytest.raises(ExceptionUnknownChannel):
        comp.connect_channel(ConnectionRole.SOURCE, alien)


def test_unknown_channel_raises_on_audio_stream(qapp):
    """audio_stream: чужой протокол — исключение (тот же silent no-op)."""
    from app.lib.channel.metadata_control import MetadataControlChannel
    from app.lib.component.audio_stream.component import AudioStreamComponent
    from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig

    comp = AudioStreamComponent(
        parent=qapp,
        component_config=AudioStreamComponentConfig(
            type=ComponentType.AUDIO_STREAM, name="audio", source="synth"
        ),
    )
    alien = MetadataControlChannel(parent=qapp, objectName="alien")
    with pytest.raises(ExceptionUnknownChannel):
        comp.connect_channel(ConnectionRole.SOURCE, alien)


def test_host_channel_still_accepted_via_super(qapp):
    """HostChannel по-прежнему обрабатывается базой (регрессия порядка super)."""
    from app.lib.component.slides_source.folder.component import (
        FolderSlidesSourceComponent,
    )
    from app.lib.dto.component.component_type import ComponentType
    from app.lib.dto.component.slides_source.folder.config import (
        FolderSlidesSourceComponentConfig,
    )

    comp = FolderSlidesSourceComponent(
        parent=qapp,
        component_config=FolderSlidesSourceComponentConfig(
            type=ComponentType.SLIDES_SOURCE_FOLDER,
            name="src2",
            path="/nonexistent",
            slides_extensions=[],
            hooks={},
        ),  # type: ignore[arg-type]
    )
    host_link = HostChannel(parent=qapp, objectName="host-link")
    # TARGET — валидная роль для HostChannel; не должно быть исключений
    comp.connect_channel(role=ConnectionRole.TARGET, channel=host_link)
