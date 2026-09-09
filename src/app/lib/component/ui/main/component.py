"""UI-компонент главного окна: связывает каналы с MainWindow."""

from app.lib.channel.base import (
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
)
from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.beats_stream_control import (
    BeatsStreamControlAction,
    BeatsStreamControlActionData,
    BeatsStreamControlChannel,
    BeatsStreamControlStateData,
)
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlAction,
    BeatsStreamTimelineControlActionData,
    BeatsStreamTimelineControlChannel,
    BeatsStreamTimelineControlStateData,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.metadata_control import (
    GetMetadataRequest,
    GetMetadataResponse,
    MetadataControlChannel,
    SetMetadataRequest,
)
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlChannel,
    SlidesStreamControlStateData,
)
from app.lib.component.ui.base import BaseUIComponent
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.timeline.status import Status as TimelineStatus
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.ui.main.config import MainUIComponentConfig
from app.lib.dto.connection.protocol import Protocol

from .main_window import MainWindow
from .status import Status as MainUIStatus
from .tap_receptor import TapReceptor


# pylint: disable-next=too-many-instance-attributes,too-many-public-methods
class MainUIComponent(BaseUIComponent[MainUIComponentConfig]):
    """UI-компонент: держит главное окно и каналы, связывает их между собой."""

    def __init__(self, /, parent, *, config) -> None:
        """Инициализировать каналы окна и показать главное окно."""
        super().__init__(parent, config=config)
        self._slides_stream_channel: SlidesStreamChannel | None = None
        self._slides_stream_control_channel: SlidesStreamControlChannel | None = None
        self._beats_stream_channel: BeatsStreamChannel | None = None
        self._beats_stream_control_channel: BeatsStreamControlChannel | None = None
        self._beats_stream_timeline_control_channel: (
            BeatsStreamTimelineControlChannel | None
        ) = None
        self._metadata_control_channel: MetadataControlChannel | None = None
        self._ui_main_window: MainWindow | None = None
        self._tap_receptor: TapReceptor | None = None
        self._slide_metadata: Metadata | None = None
        self.ui_main_window.show()

    def connect_channel(self, role: ConnectionRole, channel) -> None:
        """Раздать канал по протоколу соответствующему методу подключения."""
        super().connect_channel(role, channel)
        if isinstance(channel, BeatsStreamChannel):
            self.connect_beats_stream_channel(role=role, channel=channel)
        elif isinstance(channel, BeatsStreamControlChannel):
            self.connect_beats_stream_control_channel(role=role, channel=channel)
        elif isinstance(channel, BeatsStreamTimelineControlChannel):
            self.connect_beats_stream_timeline_control_channel(
                role=role, channel=channel
            )
        elif isinstance(channel, SlidesStreamChannel):
            self.connect_slides_stream_channel(role=role, channel=channel)
        elif isinstance(channel, SlidesStreamControlChannel):
            self.connect_slides_stream_control_channel(role=role, channel=channel)
        elif isinstance(channel, MetadataControlChannel):
            self.connect_metadata_control_channel(role=role, channel=channel)

    def connect_beats_stream_channel(
        self, role: ConnectionRole, channel: BeatsStreamChannel
    ) -> None:
        """Подключить канал потока битов (UI — приёмник)."""
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.beats_stream_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_beats_stream_control_channel(
        self, role: ConnectionRole, channel: BeatsStreamControlChannel
    ) -> None:
        """Подключить канал управления потоком битов (UI — источник)."""
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.beats_stream_control_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def connect_beats_stream_timeline_control_channel(
        self, role: ConnectionRole, channel: BeatsStreamTimelineControlChannel
    ) -> None:
        """Подключить канал управления таймлайном битов (UI — источник)."""
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.beats_stream_timeline_control_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def connect_slides_stream_channel(
        self, role: ConnectionRole, channel: SlidesStreamChannel
    ) -> None:
        """Подключить канал потока слайдов (UI — приёмник)."""
        if role == ConnectionRole.TARGET:
            channel.connect_target_channel(self.slides_stream_channel)
            return
        raise ExceptionConnectTargetAsSource(channel=channel)

    def connect_slides_stream_control_channel(
        self, role: ConnectionRole, channel: SlidesStreamControlChannel
    ) -> None:
        """Подключить канал управления потоком слайдов (UI — источник)."""
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.slides_stream_control_channel)
            self.slides_stream_control_channel.signal_get_state.emit()
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def connect_metadata_control_channel(
        self, role: ConnectionRole, channel: MetadataControlChannel
    ) -> None:
        """Подключить канал управления метаданными (UI — источник)."""
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.metadata_control_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    @property
    def beats_stream_channel(self) -> BeatsStreamChannel:
        """Канал потока битов (создаётся лениво)."""
        if self._beats_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.BEATS_STREAM}"
            channel = BeatsStreamChannel(parent=self, objectName=channel_name)
            channel.signal_beat.connect(self.on_signal_beats_stream_beat)
            self._beats_stream_channel = channel
        return self._beats_stream_channel

    @property
    def beats_stream_control_channel(self) -> BeatsStreamControlChannel:
        """Канал управления потоком битов (создаётся лениво)."""
        if self._beats_stream_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.BEATS_STREAM_CONTROL}"
            channel = BeatsStreamControlChannel(parent=self, objectName=channel_name)
            channel.signal_state.connect(self.on_signal_beats_stream_control_state)
            channel.signal_status_updated.connect(
                self.on_signal_beats_stream_control_status_updated
            )
            channel.signal_bpm_updated.connect(
                self.on_signal_beats_stream_control_bpm_updated
            )
            self._beats_stream_control_channel = channel
        return self._beats_stream_control_channel

    @property
    def beats_stream_timeline_control_channel(
        self,
    ) -> BeatsStreamTimelineControlChannel:
        """Канал управления таймлайном битов (создаётся лениво)."""
        if self._beats_stream_timeline_control_channel is None:
            channel_name = (
                f"{self.objectName()}/{Protocol.BEATS_STREAM_TIMELINE_CONTROL}"
            )
            channel = BeatsStreamTimelineControlChannel(
                parent=self, objectName=channel_name
            )
            channel.signal_state.connect(
                self.on_signal_beats_stream_timeline_control_state
            )
            self._beats_stream_timeline_control_channel = channel
        return self._beats_stream_timeline_control_channel

    @property
    def slides_stream_channel(self) -> SlidesStreamChannel:
        """Канал потока слайдов (создаётся лениво)."""
        if self._slides_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_STREAM}"
            channel = SlidesStreamChannel(parent=self, objectName=channel_name)
            channel.signal_slide.connect(self.on_signal_slides_stream_slide)
            self._slides_stream_channel = channel
        return self._slides_stream_channel

    @property
    def slides_stream_control_channel(self) -> SlidesStreamControlChannel:
        """Канал управления потоком слайдов (создаётся лениво)."""
        if self._slides_stream_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.SLIDES_STREAM_CONTROL}"
            channel = SlidesStreamControlChannel(parent=self, objectName=channel_name)
            channel.signal_state.connect(self.on_signal_slides_stream_control_state)
            self._slides_stream_control_channel = channel
        return self._slides_stream_control_channel

    @property
    def metadata_control_channel(self) -> MetadataControlChannel:
        """Канал управления метаданными (создаётся лениво)."""
        if self._metadata_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.METADATA_CONTROL}"
            channel = MetadataControlChannel(parent=self, objectName=channel_name)
            channel.signal_metadata.connect(self.on_signal_metadata_metadata)
            self._metadata_control_channel = channel
        return self._metadata_control_channel

    @property
    def metadata_control_channel_connected(self) -> bool:
        """True, если канал метаданных подключён."""
        return self._metadata_control_channel is not None

    @property
    def slide_metadata(self) -> Metadata | None:
        """Метаданные текущего слайда."""
        return self._slide_metadata

    @slide_metadata.setter
    def slide_metadata(self, val: Metadata | None):
        """Установить метаданные и уведомить окно."""
        self._slide_metadata = val
        if val is None:
            self.ui_main_window.signal_unset_slide_metadata.emit()
        else:
            self.ui_main_window.signal_slide_metadata.emit(val)

    @property
    def ui_main_window(self) -> MainWindow:
        """Главное окно (создаётся лениво и связывается с каналами)."""
        if self._ui_main_window is None:
            mw = MainWindow(logger=self.logger, config=self.config.main_window)
            mw.signal_display_previous_slide.connect(self.display_prev_slide)
            mw.signal_display_next_slide.connect(self.display_next_slide)
            mw.signal_exit.connect(self.host_channel.signal_exit)
            mw.signal_toggle_pause.connect(self.on_toggle_pause)
            mw.signal_tap.connect(self.tap_tempo)
            mw.signal_reset_tap.connect(self.reset_tap_tempo)
            mw.signal_set_slide_metadata.connect(self.set_slide_metadata)
            mw.signal_reset_beat_progress.connect(self.reset_beat_progress)
            mw.signal_next_beat.connect(self.next_beat)
            mw.signal_prev_beat.connect(self.prev_beat)
            mw.signal_reset_pattern_progress.connect(self.reset_pattern_progress)
            mw.signal_next_pattern.connect(self.next_pattern)
            mw.signal_prev_pattern.connect(self.prev_pattern)
            self._ui_main_window = mw
        return self._ui_main_window

    def on_signal_slides_stream_slide(self, slide: Slide) -> None:
        """Загрузить метаданные слайда и показать его."""
        self.load_metedata(ids=[slide.path])
        self.ui_main_window.display_slide(slide)

    def on_signal_slides_stream_control_state(
        self, state: SlidesStreamControlStateData
    ) -> None:
        """Пробросить состояние потока слайдов в окно."""
        self.ui_main_window.on_signal_slides_stream_control_state(state)

    def on_signal_beats_stream_control_state(
        self, state: BeatsStreamControlStateData
    ) -> None:
        """Пробросить состояние потока битов в окно."""
        self.ui_main_window.on_signal_beats_stream_control_state(state)

    def on_signal_beats_stream_timeline_control_state(
        self, state: BeatsStreamTimelineControlStateData
    ) -> None:
        """Пробросить состояние таймлайна битов в окно."""
        self.ui_main_window.on_signal_beats_stream_timeline_control_state(state)

    def load_metedata(self, ids: list[str]):
        """Запросить метаданные по идентификаторам слайдов."""
        if self.metadata_control_channel_connected:
            self.slide_metadata = None
            self.metadata_control_channel.signal_get_metadata.emit(
                GetMetadataRequest(ids=ids)
            )

    def timeline_status_to_main_ui_status(
        self, status: TimelineStatus
    ) -> MainUIStatus | None:
        """Сопоставить статус таймлайна со статусом UI."""
        _map: dict[TimelineStatus, MainUIStatus] = {
            TimelineStatus.PAUSED: MainUIStatus.PAUSED,
            TimelineStatus.STARTED: MainUIStatus.IN_PROGRESS,
        }
        return _map.get(status)

    async def beats_stream_control_state(
        self, state: BeatsStreamControlStateData
    ) -> bool:
        """Обработать состояние потока битов: обновить статус UI."""
        status = self.timeline_status_to_main_ui_status(status=state.status)
        processed = False
        if status is not None:
            self.ui_main_window.status = status
            processed = True
        return processed

    def on_signal_beats_stream_beat(self, beat: Beat):
        """Пробросить бит в главное окно."""
        self.ui_main_window.on_beat(beat)

    def on_signal_beats_stream_control_status_updated(self, bs_status: TimelineStatus):
        """Обновить статус UI по статусу потока битов."""
        status = self.timeline_status_to_main_ui_status(status=bs_status)
        if status is not None:
            self.ui_main_window.status = status
        else:
            raise ValueError(f"Unknown beats stream status: {bs_status}")

    def on_signal_beats_stream_control_bpm_updated(self, bpm: float) -> None:
        """Пробросить обновление BPM в окно."""
        self.ui_main_window.on_bpm_updated(bpm)

    def on_signal_metadata_metadata(self, data: GetMetadataResponse):
        """Принять загруженные метаданные."""
        if len(data.data):
            self.slide_metadata = data.data[0]

    def display_next_slide(self) -> None:
        """Отправить команду показа следующего слайда."""
        self.slides_stream_control_channel.signal_action.emit(
            SlidesStreamControlActionData(action=SlidesStreamControlAction.NEXT_SLIDE)
        )

    def display_prev_slide(self) -> None:
        """Отправить команду показа предыдущего слайда."""
        self.slides_stream_control_channel.signal_action.emit(
            SlidesStreamControlActionData(action=SlidesStreamControlAction.PREV_SLIDE)
        )

    def on_toggle_pause(self) -> None:
        """Переключить старт/стоп потока битов по статусу UI."""
        if self.ui_main_window.status in [MainUIStatus.PAUSED, MainUIStatus.IDLE]:
            self.beats_stream_control_channel.signal_action.emit(
                BeatsStreamControlActionData(action=BeatsStreamControlAction.START)
            )
        else:
            self.beats_stream_control_channel.signal_action.emit(
                BeatsStreamControlActionData(action=BeatsStreamControlAction.STOP)
            )

    def on_signal_host_connected(self):
        """Запросить текущее состояние после подключения к хосту."""
        self.beats_stream_control_channel.signal_get_state.emit()

    @property
    def tap_receptor(self) -> TapReceptor:
        """Приёмник тап-темпо (создаётся лениво)."""
        if self._tap_receptor is None:
            self._tap_receptor = TapReceptor()
        return self._tap_receptor

    def tap_tempo(self) -> None:
        """Зарегистрировать тап и передать вычисленный BPM."""
        self.tap_receptor.recept_tap()
        self.logger.debug("tap_tempo() .bpm %s", self.tap_receptor.bpm)
        if self.tap_receptor.bpm is not None:
            self.logger.debug("self.tap_receptor.bpm %s", self.tap_receptor.bpm)
            self.beats_stream_control_channel.signal_set_bpm.emit(self.tap_receptor.bpm)

    def reset_tap_tempo(self) -> None:
        """Сбросить накопленные тапы."""
        self.tap_receptor.clear_taps()

    def set_slide_metadata(self, data: Metadata) -> None:
        """Отправить метаданные на сохранение."""
        if self.metadata_control_channel_connected:
            self.metadata_control_channel.signal_set_metadata.emit(
                SetMetadataRequest(data=[data])
            )

    def reset_beat_progress(self) -> None:
        """Отправить команду сброса прогресса бита."""
        self.beats_stream_timeline_control_channel.signal_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.RESET_BEAT
            )
        )

    def next_beat(self) -> None:
        """Отправить команду перехода к следующему биту."""
        self.beats_stream_timeline_control_channel.signal_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.NEXT_BEAT
            )
        )

    def prev_beat(self) -> None:
        """Отправить команду перехода к предыдущему биту."""
        self.beats_stream_timeline_control_channel.signal_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.PREV_BEAT
            )
        )

    def reset_pattern_progress(self) -> None:
        """Отправить команду сброса прогресса паттерна."""
        self.beats_stream_timeline_control_channel.signal_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.RESET_PATTERN
            )
        )

    def next_pattern(self) -> None:
        """Отправить команду перехода к следующему паттерну."""
        self.beats_stream_timeline_control_channel.signal_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.NEXT_PATTERN
            )
        )

    def prev_pattern(self) -> None:
        """Отправить команду перехода к предыдущему паттерну."""
        self.beats_stream_timeline_control_channel.signal_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.PREV_PATTERN
            )
        )


__all__ = ["MainUIComponent"]
