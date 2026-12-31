"""UI-компонент главного окна: связывает каналы с MainWindow."""

from typing import TYPE_CHECKING, Callable

from app.lib.channel.audio_stream_control import (
    AudioControlAction,
    AudioControlActionData,
    AudioControlChannel,
)
from app.lib.channel.base import (
    ExceptionChannelNotReady,
    ExceptionConnectSourceAsTarget,
    ExceptionConnectTargetAsSource,
    ExceptionUnknownChannel,
)
from app.lib.channel.beats_stream import BeatsStreamChannel
from app.lib.channel.beats_stream_control import (
    BeatsStreamControlAction,
    BeatsStreamControlActionData,
    BeatsStreamControlChannel,
    BeatsStreamControlStateData,
)
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlActionData,
    BeatsStreamTimelineControlChannel,
    BeatsStreamTimelineControlStateData,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.metadata_control import (
    AllTagsResponse,
    GetAllTagsRequest,
    GetMetadataRequest,
    GetMetadataResponse,
    GetMetadataStateRequest,
    MetadataControlChannel,
    MetadataStateData,
    SetMetadataRequest,
)
from app.lib.channel.slides_stream import (
    SlidesStreamChannel,
    SlidesStreamPredictionData,
)
from app.lib.channel.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlChannel,
    SlidesStreamControlStateData,
)
from app.lib.component.ui.base import BaseUIComponent
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.phase_feedback import PhaseFeedbackData
from app.lib.dto.component.beats_stream.timeline.status import Status as TimelineStatus
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.ui.main.config import MainUIComponentConfig
from app.lib.dto.connection.protocol import Protocol

from .main_window import MainWindow
from .status import Status as MainUIStatus
from .tap_receptor import TapReceptor

if TYPE_CHECKING:
    from .calibration_dialog import CalibrationTarget


# pylint: disable-next=too-many-instance-attributes,too-many-public-methods
class MainUIComponent(BaseUIComponent[MainUIComponentConfig]):
    """UI-компонент: держит главное окно и каналы, связывает их между собой."""

    def __init__(self, /, parent, *, component_config, app_config=None) -> None:
        """Инициализировать каналы окна и показать главное окно.

        Args:
            parent: QObject-родитель (хост).
            component_config: DTO-конфигурация компонента.
            app_config: конфиг приложения — путь к файлу и запись
                dock-раскладки; ``None`` — компонент создан вне хоста.
        """
        super().__init__(
            parent, component_config=component_config, app_config=app_config
        )
        self._slides_stream_channel: SlidesStreamChannel | None = None
        self._slides_stream_control_channel: SlidesStreamControlChannel | None = None
        self._beats_stream_channel: BeatsStreamChannel | None = None
        self._beats_stream_control_channel: BeatsStreamControlChannel | None = None
        self._beats_stream_timeline_control_channel: (
            BeatsStreamTimelineControlChannel | None
        ) = None
        self._metadata_control_channel: MetadataControlChannel | None = None
        self._audio_control_channel: AudioControlChannel | None = None
        self._ui_main_window: MainWindow | None = None
        self._tap_receptor: TapReceptor | None = None
        self.ui_main_window.show()

    def connect_channel(self, role: ConnectionRole, channel) -> bool:
        """Раздать канал по протоколу соответствующему методу подключения."""
        handlers: dict[
            type,
            Callable[..., None],
        ] = {
            BeatsStreamChannel: self.connect_beats_stream_channel,
            BeatsStreamControlChannel: self.connect_beats_stream_control_channel,
            BeatsStreamTimelineControlChannel: (
                self.connect_beats_stream_timeline_control_channel
            ),
            SlidesStreamChannel: self.connect_slides_stream_channel,
            SlidesStreamControlChannel: self.connect_slides_stream_control_channel,
            MetadataControlChannel: self.connect_metadata_control_channel,
            AudioControlChannel: self.connect_audio_control_channel,
        }
        for channel_type, handler in handlers.items():
            if isinstance(channel, channel_type):
                handler(role=role, channel=channel)
                return True
        if super().connect_channel(role, channel):
            return True
        raise ExceptionUnknownChannel(channel=channel)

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
    def audio_control_channel(self) -> AudioControlChannel:
        """Канал управления audio_stream (UI — источник; создаётся лениво)."""
        if self._audio_control_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.AUDIO_CONTROL}"
            channel = AudioControlChannel(parent=self, objectName=channel_name)
            channel.signal_waveform.connect(self.on_signal_audio_waveform)
            self._audio_control_channel = channel
        return self._audio_control_channel

    def connect_audio_control_channel(
        self, role: ConnectionRole, channel: AudioControlChannel
    ) -> None:
        """Подключить канал управления audio_stream (UI — источник)."""
        if role == ConnectionRole.SOURCE:
            channel.connect_source_channel(self.audio_control_channel)
            return
        raise ExceptionConnectSourceAsTarget(channel=channel)

    def on_signal_audio_waveform(self, chunk) -> None:
        """Чанк огибающей из канала: пробросить в виджет осциллограммы."""
        window = self.ui_main_window
        if window.waveform_info_widget is not None:
            window.waveform_info_widget.on_waveform_chunk(chunk)

    @property
    def beats_stream_channel(self) -> BeatsStreamChannel:
        """Канал потока битов (создаётся лениво)."""
        if self._beats_stream_channel is None:
            channel_name = f"{self.objectName()}/{Protocol.BEATS_STREAM}"
            channel = BeatsStreamChannel(parent=self, objectName=channel_name)
            channel.signal_beat.connect(self.on_signal_beats_stream_beat)
            channel.signal_phase_feedback.connect(
                self.on_signal_beats_stream_phase_feedback
            )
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
            channel.signal_bpm_measured.connect(
                self.on_signal_beats_stream_control_bpm_measured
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
            channel.signal_prediction.connect(self.on_signal_slides_stream_prediction)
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
            channel.signal_all_tags.connect(self.on_signal_metadata_all_tags)
            channel.signal_state.connect(self.on_signal_metadata_state)
            self._metadata_control_channel = channel
        return self._metadata_control_channel

    @property
    def metadata_control_channel_connected(self) -> bool:
        """True, если канал метаданных подключён."""
        return self._metadata_control_channel is not None

    @property
    def slide_metadata(self) -> Metadata | None:
        """Метаданные текущего слайда (единственный источник — окно)."""
        return self.ui_main_window.slide_metadata

    @slide_metadata.setter
    def slide_metadata(self, val: Metadata | None) -> None:
        """Установить метаданные в окне (напрямую, без кругового сигнала)."""
        self.ui_main_window.set_slide_metadata(val)

    @property
    def ui_main_window(self) -> MainWindow:
        """Главное окно (создаётся лениво и связывается с каналами)."""
        if self._ui_main_window is None:
            mw = MainWindow(
                logger=self.logger, config=self.component_config.main_window
            )
            mw.signal_display_previous_slide.connect(self.display_prev_slide)
            mw.signal_display_next_slide.connect(self.display_next_slide)
            mw.signal_exit.connect(self.on_exit_request)
            mw.signal_toggle_pause.connect(self.on_toggle_pause)
            mw.signal_tap.connect(self.tap_tempo)
            mw.signal_reset_tap.connect(self.reset_tap_tempo)
            mw.signal_set_slide_metadata.connect(self.set_slide_metadata)
            mw.signal_timeline_action.connect(self.send_timeline_action)
            # калибровка захвата: цель собирает компонент (у окна нет доступа
            # к чужим компонентам), принятое значение применяется тут же
            mw.calibration_provider = self.calibration_target
            mw.calibration_applier = self.apply_capture_latency
            # путь конфиг-файла: окно конфигурации читает файл и пишет Save
            mw.config_path = self.config_path
            # политика исполнения кода и манифест: суффикс заголовка и
            # диалог «Code execution…» (гейт согласия уже отработал)
            if self.app_config is not None:
                mw.code_manifest = self.app_config.code_manifest
                mw.code_policy = self.app_config.code_policy
            self._ui_main_window = mw
        return self._ui_main_window

    @property
    def config_path(self) -> str | None:
        """Путь конфиг-файла приложения (производное от ``app_config``)."""
        if self.app_config is None:
            return None
        return self.app_config.config_file_path

    def on_exit_request(self) -> None:
        """Запросить завершение у хоста (``signal_exit`` без payload)."""
        self.send(self.host_channel, self.host_channel.signal_exit)

    def calibration_target(self) -> "CalibrationTarget | None":
        """Что калибровать: первый ``audio_stream`` хоста.

        ``capture_latency_ms`` берётся из ФАЙЛА конфига (не из DTO: overlay при
        загрузке уже мог записать туда измеренное значение, и источник
        выглядел бы «из конфига»).

        Returns:
            Цель калибровки или ``None``, если в конфиге нет захвата.
        """
        # импорт ленивый: audio_stream тянет aubio и numpy, а ui-компонент
        # грузится во всех тестах и в редакторе конфига
        from app.lib.component.audio_stream.component import (
            DEFAULT_CAPTURE_LATENCY_MS,
        )

        from .calibration_dialog import build_target

        components = getattr(self.parent(), "components", None)
        if components is None:
            return None
        for component in components:
            config = component.component_config
            if not isinstance(config, AudioStreamComponentConfig):
                continue
            default_ms = DEFAULT_CAPTURE_LATENCY_MS.get(config.source, 0.0)
            return build_target(config, self.config_path, default_ms)
        return None

    def apply_capture_latency(self, value: float | None) -> None:
        """Применить измеренную поправку к работающему захвату.

        ``capture_latency_ms`` читается на каждом бите, поэтому следующий
        распознанный бит считается уже с новым числом — перезапуск не нужен.
        ``None`` возвращает дефолт по типу источника (сброс калибровки).
        """
        components = getattr(self.parent(), "components", None)
        if components is None:
            return
        for component in components:
            config = component.component_config
            if not isinstance(config, AudioStreamComponentConfig):
                continue
            config.capture_latency_ms = value
            self.logger.info("capture_latency_ms applied to %s: %s", config.name, value)

    def on_signal_slides_stream_slide(self, slide: Slide) -> None:
        """Загрузить метаданные слайда и показать его."""
        self.load_metadata(ids=[slide.path])
        self.ui_main_window.display_slide(slide)

    def on_signal_slides_stream_prediction(
        self, prediction: SlidesStreamPredictionData
    ) -> None:
        """Пре-декодировать кандидатов следующего слайда (мгновенный показ).

        Срок ``prediction.t_due_ns`` — время следующей точки сетки: подготовку
        к нему ставит сам дисплей, чтобы декод не попадал в кадр перехода, а
        также чтобы получить метрику «подготовлено вовремя».
        """
        paths = [slide.path for slide in prediction.slides]
        if paths:
            self.ui_main_window.display.prepare_slides(
                paths, t_due_ns=prediction.t_due_ns
            )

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

    def load_metadata(self, ids: list[str]) -> None:
        """Запросить метаданные по идентификаторам слайдов."""
        if self.metadata_control_channel_connected:
            self.slide_metadata = None
            self.send(
                self.metadata_control_channel,
                self.metadata_control_channel.signal_get_metadata,
                GetMetadataRequest(ids=ids),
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

    def on_signal_beats_stream_beat(self, beat: Beat):
        """Пробросить бит в главное окно."""
        self.ui_main_window.on_beat(beat)

    def on_signal_beats_stream_phase_feedback(self, feedback: PhaseFeedbackData):
        """Пробросить вердикт фазовой петли в главное окно."""
        self.ui_main_window.on_phase_feedback(feedback)

    def on_signal_beats_stream_control_status_updated(self, bs_status: TimelineStatus):
        """Обновить статус UI по статусу потока битов.

        Неизвестный статус не роняет Qt-слот (исключение в слоте
        молча теряет стек) — логируется и игнорируется.
        """
        status = self.timeline_status_to_main_ui_status(status=bs_status)
        if status is not None:
            self.ui_main_window.status = status
        else:
            self.logger.warning("Unknown beats stream status: %s", bs_status)

    def on_signal_beats_stream_control_bpm_updated(self, bpm: float) -> None:
        """Пробросить обновление BPM в окно."""
        self.ui_main_window.on_bpm_updated(bpm)

    def on_signal_beats_stream_control_bpm_measured(self, bpm: float) -> None:
        """Пробросить измеренный BPM (phase) в окно."""
        self.ui_main_window.on_bpm_measured(bpm)

    def on_signal_metadata_metadata(self, data: GetMetadataResponse):
        """Принять загруженные метаданные."""
        if len(data.data):
            self.slide_metadata = data.data[0]

    def on_signal_metadata_all_tags(self, data: AllTagsResponse):
        """Принять все теги хранилища метаданных и передать в окно."""
        self.ui_main_window.on_all_tags(data.tags)

    def on_signal_metadata_state(self, data: MetadataStateData):
        """Принять состояние хранилища: read-only пакет запрещает запись."""
        self.ui_main_window.metadata_read_only = data.read_only

    def display_next_slide(self) -> None:
        """Отправить команду показа следующего слайда."""
        self.send(
            self.slides_stream_control_channel,
            self.slides_stream_control_channel.signal_action,
            SlidesStreamControlActionData(action=SlidesStreamControlAction.NEXT_SLIDE),
        )

    def display_prev_slide(self) -> None:
        """Отправить команду показа предыдущего слайда."""
        self.send(
            self.slides_stream_control_channel,
            self.slides_stream_control_channel.signal_action,
            SlidesStreamControlActionData(action=SlidesStreamControlAction.PREV_SLIDE),
        )

    def on_toggle_pause(self) -> None:
        """Переключить старт/стоп потока битов по статусу UI."""
        action = (
            BeatsStreamControlAction.START
            if self.ui_main_window.status in [MainUIStatus.PAUSED, MainUIStatus.IDLE]
            else BeatsStreamControlAction.STOP
        )
        self.send(
            self.beats_stream_control_channel,
            self.beats_stream_control_channel.signal_action,
            BeatsStreamControlActionData(action=action),
        )
        # захват аудио живёт синхронно с паузой: при STOP захват
        # останавливается, при START — запускается заново (worker-поток)
        audio_action = (
            AudioControlAction.START
            if action == BeatsStreamControlAction.START
            else AudioControlAction.STOP
        )
        try:
            self.send(
                self.audio_control_channel,
                self.audio_control_channel.signal_action,
                AudioControlActionData(action=audio_action),
            )
        except ExceptionChannelNotReady:
            # audio_stream не в конфиге — осциллограммы и битов из аудио нет
            self.logger.debug("audio control channel not ready — action skipped")

    def on_signal_host_connected(self):
        """Запросить текущее состояние после подключения к хосту."""
        self.send(
            self.beats_stream_control_channel,
            self.beats_stream_control_channel.signal_get_state,
        )
        self.send(
            self.slides_stream_control_channel,
            self.slides_stream_control_channel.signal_get_state,
        )
        self.load_all_tags()
        if self.metadata_control_channel_connected:
            self.send(
                self.metadata_control_channel,
                self.metadata_control_channel.signal_get_state,
                GetMetadataStateRequest(),
            )
        self._request_audio_waveform_if_needed()

    def save_layout_to_config(self) -> None:
        """Сохранить dock-раскладку окна в конфиг-файл.

        Работает только когда компоненту передан конфиг приложения и у
        окна есть docks-секция. Ошибки не роняют завершение приложения.
        """
        config = self.app_config
        if config is None:
            self.logger.warning("config file access not wired — layout not saved")
            return
        window = self.ui_main_window
        if window.config is None or window.config.docks is None:
            return
        docks = window.config.docks
        config.save_docks_layout(
            component_name=self.name,
            dock_state=docks.dock_state,
            overlay_visible=docks.overlay_visible,
        )

    def on_application_exit(self) -> None:
        """Сохранить dock-раскладку окна: хост о раскладке не знает."""
        self.save_layout_to_config()

    def _request_audio_waveform_if_needed(self) -> None:
        """Есть виджет осциллограммы — включить передачу огибающей у источника."""
        if self.ui_main_window.waveform_info_widget is not None:
            try:
                self.send(
                    self.audio_control_channel,
                    self.audio_control_channel.signal_set_waveform_enabled,
                    True,
                )
            except ExceptionChannelNotReady:
                self.logger.debug("audio control channel not ready — waveform skipped")

    def load_all_tags(self) -> None:
        """Запросить все теги хранилища для подсказок автодополнения."""
        if self.metadata_control_channel_connected:
            self.send(
                self.metadata_control_channel,
                self.metadata_control_channel.signal_get_all_tags,
                GetAllTagsRequest(),
            )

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
            self.send(
                self.beats_stream_control_channel,
                self.beats_stream_control_channel.signal_set_bpm,
                self.tap_receptor.bpm,
            )

    def reset_tap_tempo(self) -> None:
        """Сбросить накопленные тапы."""
        self.tap_receptor.clear_taps()

    def set_slide_metadata(self, data: Metadata) -> None:
        """Отправить метаданные на сохранение и попросить слайдстрим обновиться.

        После сохранения тегов/оценки декларативная очередь должна увидеть
        новые данные: слайдстрим получает явное действие
        ``REFRESH_METADATA`` (фонового слежения за файлом нет).
        """
        if self.metadata_control_channel_connected:
            self.send(
                self.metadata_control_channel,
                self.metadata_control_channel.signal_set_metadata,
                SetMetadataRequest(data=[data]),
            )
        self.refresh_slide_metadata()

    def refresh_slide_metadata(self) -> None:
        """Попросить слайдстрим перезапросить метаданные библиотеки."""
        try:
            self.send(
                self.slides_stream_control_channel,
                self.slides_stream_control_channel.signal_action,
                SlidesStreamControlActionData(
                    action=SlidesStreamControlAction.REFRESH_METADATA
                ),
            )
        except ExceptionChannelNotReady:
            # конфиг без slides_stream — обновлять нечего
            self.logger.debug(
                "slides stream control channel not ready — refresh skipped"
            )

    def send_timeline_action(
        self, action: BeatsStreamTimelineControlActionData
    ) -> None:
        """Отправить команду таймлайну битов по каналу управления.

        Args:
            action: Команда, пришедшая от окна (слот сигнала
                ``signal_timeline_action``).
        """
        self.send(
            self.beats_stream_timeline_control_channel,
            self.beats_stream_timeline_control_channel.signal_action,
            action,
        )


__all__ = ["MainUIComponent"]
