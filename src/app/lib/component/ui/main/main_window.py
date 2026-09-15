"""Главное окно приложения Showtime: отображение слайдов и статусных виджетов."""

from contextlib import contextmanager
from logging import Logger, LoggerAdapter, getLogger
from typing import Iterator, List, cast

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QCloseEvent,
    QResizeEvent,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QMainWindow,
    QStackedLayout,
    QWidget,
)

from app.lib.channel.beats_stream_control import BeatsStreamControlStateData
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlAction,
    BeatsStreamTimelineControlActionData,
    BeatsStreamTimelineControlStateData,
)
from app.lib.channel.slides_stream_control import SlidesStreamControlStateData
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.ui.main.config import MainUIMainWindowConfig

from .beat_info import BeatInfo
from .bpm_info import BpmInfo
from .display import Display
from .fullscreen_controller import FullscreenController
from .overlay import Overlay
from .overlay_factory import OverlayFactory
from .shortcut_engine import ShortcutEngine
from .slides_stream_info import SlidesStreamInfo
from .status import Status
from .tags_controller import TagsController
from .waveform_info import WaveformInfo


# pylint: disable-next=too-many-instance-attributes,too-many-public-methods
class MainWindow(QMainWindow):
    """Главное окно приложения: показ слайдов, оверлей и горячие клавиши.

    Окно эмитит сигналы пользовательских действий (пауза, тап-темпо,
    навигация по слайдам и битам, метаданные), которые подключаются
    компонентом :class:`MainUIComponent` к соответствующим каналам.
    """

    signal_toggle_pause = Signal()
    signal_slide_metadata = Signal(Metadata)
    signal_unset_slide_metadata = Signal()
    signal_set_slide_metadata = Signal(Metadata)
    signal_display_next_slide = Signal()
    signal_display_previous_slide = Signal()
    signal_tap = Signal()
    signal_reset_tap = Signal()
    signal_timeline_action = Signal(BeatsStreamTimelineControlActionData)

    signal_exit = Signal()

    def __init__(
        self,
        logger: Logger | LoggerAdapter = getLogger(__name__),
        config: MainUIMainWindowConfig | None = None,
    ) -> None:
        """Инициализировать окно и построить интерфейс.

        Args:
            logger: Логгер компонента (может быть адаптером).
            config: Конфигурация главного окна (оверлей, шорткаты).
        """
        super().__init__()
        self.logger = logger
        self.config = config
        self._main_layout = QStackedLayout()
        self._overlay: Overlay | None = None
        self._display: Display | None = None
        self._central_widget: QWidget | None = None
        self._slide_metadata: Metadata | None = None
        self.beat_info_widget: BeatInfo | None = None
        self.bpm_info_widget: BpmInfo | None = None
        self.slides_stream_info_widget: SlidesStreamInfo | None = None
        self.waveform_info_widget: WaveformInfo | None = None
        self._overlay_factory = OverlayFactory(self)
        self._fullscreen_controller = FullscreenController(self)
        self._shortcut_engine = ShortcutEngine(self, self, config)
        self._tags_controller = TagsController(self, logger)
        self.slide: Slide | None = None
        self._status = Status.IDLE

        self.signal_slide_metadata.connect(self.set_slide_metadata)
        self.signal_unset_slide_metadata.connect(lambda: self.set_slide_metadata(None))

        self.initUI()

    def initUI(self) -> None:  # pylint: disable=invalid-name
        """Настроить заголовок, основное представление, шорткаты и размер."""
        self.setWindowTitle(self.main_window_title)
        self.init_main_view()

        self._shortcut_engine.create_shortcuts()
        self.showMaximized()

    def init_main_view(self) -> None:
        """Добавить отображение слайдов и оверлей в основной стек layout."""
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setStackingMode(QStackedLayout.StackingMode.StackAll)
        self._central_widget = QWidget(self)
        self.setCentralWidget(self._central_widget)
        self._central_widget.setLayout(self._main_layout)

        self._display = Display(self.config.display if self.config else None)
        self._main_layout.addWidget(self._display.view)

        if self.config and self.config.overlay is not None:
            self._overlay = self._overlay_factory.create(self.config.overlay)
            # созданные информационные виджеты запоминаем для проброса состояний
            registry = self._overlay_factory.widget_registry
            self.beat_info_widget = cast(BeatInfo | None, registry.get("beat_info"))
            self.bpm_info_widget = cast(BpmInfo | None, registry.get("bpm_info"))
            self.slides_stream_info_widget = cast(
                SlidesStreamInfo | None, registry.get("slides_stream_info")
            )
            self.waveform_info_widget = cast(
                WaveformInfo | None, registry.get("waveform_info")
            )
            self._main_layout.addWidget(self._overlay)
            self._main_layout.setCurrentIndex(1)

    @property
    def main_layout(self) -> QStackedLayout:
        """Основной стековый layout окна (создаётся в init_main_view)."""
        return self._main_layout

    @property
    def central_widget(self) -> QWidget:
        """Центральный виджет окна."""
        assert self._central_widget is not None
        return self._central_widget

    @property
    def overlay(self) -> Overlay | None:
        """Оверлей с инфо-виджетами (None, если не задан в конфиге)."""
        return self._overlay

    @property
    def display(self) -> Display:
        """Виджет отображения слайдов (создаётся в init_main_view)."""
        assert self._display is not None
        return self._display

    def show_tags_dialog(self) -> None:
        """Модально открыть диалог редактирования тегов слайда."""
        if self.slide_metadata is None:
            self.logger.warning("cant tag  missing metadata")
            return
        self._tags_controller.show_tags_dialog(self.slide_metadata)

    @property
    def tags_suggestions(self) -> List[str]:
        """Подсказки тегов (владелец — TagsController)."""
        return self._tags_controller.suggestions

    def on_all_tags(self, tags: List[str]) -> None:
        """Загрузить базовые подсказки тегов из хранилища метаданных."""
        self._tags_controller.set_base_tags(tags)

    def vote_slide(self) -> None:
        """Модально запросить оценку слайда и сохранить её в метаданных."""
        if self.slide_metadata is None:
            self.logger.warning("cant vote missing metadata")
            return
        self._tags_controller.vote_slide(self.slide_metadata)

    def tap_tempo(self) -> None:
        """Эмитить сигнал тапа для определения темпа."""
        self.signal_tap.emit()

    def reset_tap_tempo(self) -> None:
        """Эмитить сигнал сброса тап-темпо."""
        self.signal_reset_tap.emit()

    def enter_fullscreen(self) -> None:
        """Развернуть окно на весь экран (делегат FullscreenController)."""
        self._fullscreen_controller.enter_fullscreen()

    def exit_fullscreen(self) -> None:
        """Вернуть окно в развёрнутый (maximized) режим (делегат)."""
        self._fullscreen_controller.exit_fullscreen()

    def toggle_fullscreen(self) -> None:
        """Переключить полноэкранный режим (делегат)."""
        self._fullscreen_controller.toggle_fullscreen()

    def resizeEvent(self, event: QResizeEvent) -> None:  # pylint: disable=invalid-name
        """Пробросить изменение размера окна в отображение слайдов.

        Args:
            event: Qt-событие изменения размера.
        """
        self.display.resizeEvent(event)

    def cancel_action(self) -> None:
        """Выйти из полноэкранного режима (действие Cancel)."""
        if self._fullscreen_controller.is_fullscreen:
            self.exit_fullscreen()

    def display_slide(self, slide: Slide) -> None:
        """Запомнить слайд и показать его в отображении.

        Args:
            slide: Слайд для показа.
        """
        self.slide = slide
        self.display.display_slide(slide)

    def closeEvent(self, event: QCloseEvent) -> None:  # pylint: disable=invalid-name
        """Эмитить сигнал выхода при закрытии окна.

        Args:
            event: Qt-событие закрытия.
        """
        self.signal_exit.emit()
        return super().closeEvent(event)

    def toggle_pause(self) -> None:
        """Эмитить сигнал паузы/возобновления битов."""
        self.signal_toggle_pause.emit()

    def display_next_slide(self) -> None:
        """Эмитить сигнал показа следующего слайда."""
        self.signal_display_next_slide.emit()

    def display_previous_slide(self) -> None:
        """Эмитить сигнал показа предыдущего слайда."""
        self.signal_display_previous_slide.emit()

    def _emit_timeline_action(self, action: BeatsStreamTimelineControlAction) -> None:
        """Эмитить команду таймлайну битов (общий хелпер методов ниже).

        Args:
            action: Команда таймлайна.
        """
        self.signal_timeline_action.emit(
            BeatsStreamTimelineControlActionData(action=action)
        )

    def reset_beat_progress(self) -> None:
        """Эмитить команду сброса прогресса бита."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.RESET_BEAT)

    def next_beat(self) -> None:
        """Эмитить команду перехода к следующему биту."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.NEXT_BEAT)

    def prev_beat(self) -> None:
        """Эмитить команду перехода к предыдущему биту."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.PREV_BEAT)

    def reset_pattern_progress(self) -> None:
        """Эмитить команду сброса прогресса паттерна."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.RESET_PATTERN)

    def next_pattern(self) -> None:
        """Эмитить команду перехода к следующему паттерну."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.NEXT_PATTERN)

    def prev_pattern(self) -> None:
        """Эмитить команду перехода к предыдущему паттерну."""
        self._emit_timeline_action(BeatsStreamTimelineControlAction.PREV_PATTERN)

    @property
    def status(self) -> Status:
        """Текущий статус главного окна."""
        return self._status

    @status.setter
    def status(self, value: Status) -> None:
        """Установить статус и обновить заголовок окна при изменении."""
        if self._status != value:
            self._status = value
            self.setWindowTitle(self.main_window_title)

    @Slot(Status)
    def update_status(self, value: Status) -> None:
        """Слот обновления статуса окна.

        Args:
            value: Новый статус.
        """
        self.status = value

    @property
    def main_window_title(self) -> str:
        """Заголовок окна с текущим статусом."""
        return f"Showtime({self.status})"

    @property
    def is_paused(self) -> bool:
        """True, если окно на паузе или в idle."""
        return self.status in [Status.PAUSED, Status.IDLE]

    @contextmanager
    def pause_on(self) -> Iterator[bool]:
        """Контекстный менеджер: поставить паузу и вернуть её по выходу.

        Yields:
            True, если пауза была поставлена этим менеджером.
        """
        was_paused = False

        if not self.is_paused:
            was_paused = True
            self.toggle_pause()
        try:
            yield was_paused
        finally:
            if was_paused:
                self.toggle_pause()

    @property
    def slide_metadata(self) -> Metadata | None:
        """Метаданные текущего слайда (создаются лениво из пути слайда)."""
        if self._slide_metadata is None:
            if self.slide is not None:
                self.slide_metadata = Metadata(id=self.slide.path)
            else:
                self.logger.info("slide is not available")

        return self._slide_metadata

    @slide_metadata.setter
    def slide_metadata(self, value: None | Metadata) -> None:
        """Установить метаданные слайда (с игнорированием одинаковых значений)."""
        if self._slide_metadata != value:
            self._slide_metadata = value

    def set_slide_metadata(self, val: None | Metadata) -> None:
        """Установить метаданные слайда.

        Args:
            val: Новые метаданные или None для сброса.
        """
        self.slide_metadata = val

    def push_slide_metadata(self, data: Metadata) -> None:
        """Эмитить сигнал сохранения метаданных слайда.

        Args:
            data: Метаданные для сохранения.
        """
        self.signal_set_slide_metadata.emit(data)

    def on_beat(self, beat: Beat) -> None:
        """Пробросить бит в виджет информации о бите.

        Args:
            beat: Данные бита.
        """
        if self.beat_info_widget:
            self.beat_info_widget.on_beat(beat=beat)

    def on_bpm_updated(self, bpm: float) -> None:
        """Пробросить обновление BPM в виджет BPM.

        Args:
            bpm: Новое значение BPM.
        """
        if self.bpm_info_widget:
            self.bpm_info_widget.on_bpm_updated(bpm=bpm)

    def _show_bpm(self, bpm: float | None) -> None:
        """Показать BPM в виджете BPM (общий хелпер обработчиков состояния).

        Args:
            bpm: Новое значение BPM.
        """
        if self.bpm_info_widget and bpm is not None:
            self.bpm_info_widget.show_bpm(bpm)

    def on_signal_slides_stream_control_state(
        self, state: SlidesStreamControlStateData
    ) -> None:
        """Пробросить состояние управления потоком слайдов в виджет.

        Args:
            state: Состояние потока слайдов.
        """
        if self.slides_stream_info_widget:
            self.slides_stream_info_widget.on_state(state=state)

    def on_signal_beats_stream_control_state(
        self, state: BeatsStreamControlStateData
    ) -> None:
        """Отобразить BPM из состояния управления потоком битов.

        Args:
            state: Состояние управления потоком битов.
        """
        self._show_bpm(state.bpm)

    def on_signal_beats_stream_timeline_control_state(
        self, state: BeatsStreamTimelineControlStateData
    ) -> None:
        """Отобразить BPM из состояния таймлайна битов.

        Args:
            state: Состояние управления таймлайном.
        """
        self._show_bpm(state.bpm)
