"""Главное окно приложения Showtime: отображение слайдов и статусных виджетов."""

from contextlib import contextmanager
from logging import Logger, LoggerAdapter, getLogger
from typing import List, cast

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QPalette,
    QResizeEvent,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QDialog,
    QInputDialog,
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
from .grid import Grid
from .overlay import Overlay
from .overlay_factory import OverlayFactory
from .shortcut_engine import ShortcutEngine, get_tree_levels
from .slides_stream_info import SlidesStreamInfo
from .status import Status
from .tags.tags_input_dialog import TagsInputDialog


def tags_to_text(tags: list[str]) -> str:
    """Собрать список тегов в одну строку через пробел."""
    return " ".join(tags)


def text_to_tags(text: str) -> list[str]:
    """Разбить строку тегов на список непустых тегов."""
    return list(filter(lambda tag: len(tag) > 0, text.split(" ")))


class Color(QWidget):  # pylint: disable=too-few-public-methods
    """Виджет-заглушка, залитый заданным цветом через палитру."""

    def __init__(self, color: str) -> None:
        """Задать цвет фона виджета.

        Args:
            color: Строковое обозначение цвета (например, "#ff0000").
        """
        super().__init__()
        self.setAutoFillBackground(True)

        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(color))
        self.setPalette(palette)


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
        self._main_layout: QStackedLayout | None = None
        self._overlay: Overlay | None = None
        self._display: Display | None = None
        self._central_widget: QWidget | None = None
        self.beat_info_widget: BeatInfo | None = None
        self.bpm_info_widget: BpmInfo | None = None
        self.slides_stream_info_widget: SlidesStreamInfo | None = None
        self._slide_metadata: Metadata | None = None
        self._grid: Grid | None = None
        self._overlay_factory = OverlayFactory(self)
        self._shortcut_engine = ShortcutEngine(self, self, config)
        self.slide: Slide | None = None
        self.is_fullscreen = False
        self._status = Status.IDLE
        self._listen_hotkeys = True
        self.tags_suggestions: List[str] = []

        # --- Memory Store for Position and Size ---
        # Storing raw geometry bytes lets us destroy the dialog object entirely
        self._saved_dialog_geometry: bytes | None = None

        self.signal_slide_metadata.connect(self.set_slide_metadata)
        self.signal_unset_slide_metadata.connect(lambda: self.set_slide_metadata(None))

        self.initUI()

    def initUI(self) -> None:  # pylint: disable=invalid-name
        """Настроить заголовок, основное представление, шорткаты и размер."""
        self.setWindowTitle(self.main_window_title)
        self.init_main_view()

        self._shortcut_engine.create_shortcuts()
        self.showMaximized()
        # self.show()

    def init_main_view(self) -> None:
        """Добавить отображение слайдов и оверлей в основной стек layout."""
        self.main_layout.addWidget(self.display.view)
        if self.overlay:
            self.main_layout.addWidget(self.overlay)
            self.main_layout.setCurrentIndex(1)

    @property
    def main_layout(self) -> QStackedLayout:
        """Основной стековый layout окна (создаётся лениво)."""
        if self._main_layout is None:
            # Create a QGraphicsView and set it as the central widget
            # self._main_layout = QVBoxLayout(self.central_widget)
            self._main_layout = QStackedLayout(self.central_widget)
            self._main_layout.setContentsMargins(0, 0, 0, 0)
            self._main_layout.setStackingMode(QStackedLayout.StackingMode.StackAll)
        return self._main_layout

    @property
    def central_widget(self) -> QWidget:
        """Центральный виджет окна (создаётся лениво)."""
        if self._central_widget is None:
            self._central_widget = QWidget(self)
            self.setCentralWidget(self._central_widget)
        return self._central_widget

    @property
    def overlay(self) -> Overlay | None:
        """Оверлей с инфо-виджетами (создаётся лениво по конфигу)."""
        if self._overlay is None and self.config and self.config.overlay is not None:
            self._overlay = self._overlay_factory.create(self.config.overlay)
            # созданные информационные виджеты запоминаем для проброса состояний
            registry = self._overlay_factory.widget_registry
            self.beat_info_widget = cast("BeatInfo | None", registry.get("beat_info"))
            self.bpm_info_widget = cast("BpmInfo | None", registry.get("bpm_info"))
            self.slides_stream_info_widget = cast(
                "SlidesStreamInfo | None", registry.get("slides_stream_info")
            )
        return self._overlay

    @property
    def grid(self) -> Grid:
        """Сетка для размещения дополнительных виджетов (создаётся лениво)."""
        if self._grid is None:
            self._grid = Grid(self)
            self.main_layout.addWidget(self._grid)
            self.main_layout.setCurrentIndex(1)
            self._grid.layout.addWidget(QWidget(self), 0, 0)
            self._grid.layout.addWidget(QWidget(self), 2, 2)

        return self._grid

    def toggle_listen_hotkeys(self) -> None:
        """Переключить режим обработки горячих клавиш."""
        self._listen_hotkeys = not self._listen_hotkeys

    def show_tags_dialog(self) -> None:
        """Модально открыть диалог редактирования тегов слайда."""
        with self.pause_on():
            if self.slide_metadata is None:
                self.logger.warning("cant tag  missing metadata")
                return

            tags_list = self.slide_metadata.tags if self.slide_metadata.tags else []

            dialog: TagsInputDialog = TagsInputDialog(
                title="slide tags",
                label_text="Add relevant tags:",
                tags_list=tags_list,
                suggestions=self.tags_suggestions,
                parent=self,
            )

            # Restore the position/size from the previous call if it exists
            if self._saved_dialog_geometry is not None:
                dialog.restoreGeometry(self._saved_dialog_geometry)

            dialog.tags_widget.line_edit.setFocus()

            # exec() blocks code progression until the dialog frame closes
            if dialog.exec() == QDialog.DialogCode.Accepted:
                selected_tags = dialog.get_selected_tags()
                new_tags = [i for i in selected_tags if i not in tags_list]
                self.append_tags_suggestions(tags=new_tags)
                self.slide_metadata.tags = selected_tags
                self.push_slide_metadata(self.slide_metadata)

            # 5. Extract and save the final window layout before it is garbage collected
            # convert to bytes via bytes() since QByteArray can clear out out-of-scope
            self._saved_dialog_geometry = bytes(dialog.saveGeometry().data())

    def append_tags_suggestions(self, tags: List[str]) -> None:
        """Пополнить подсказки тегов уровнями иерархии новых тегов."""
        suggestions = [
            level for tag in tags for level in get_tree_levels(tree_string=tag)
        ]

        self.tags_suggestions = list(set(self.tags_suggestions) | set(suggestions))

    def vote_slide(self) -> None:
        """Модально запросить оценку слайда и сохранить её в метаданных."""
        if self.slide_metadata is None:
            self.logger.warning("cant vote missing metadata")
            return

        with self.pause_on():
            val, ok = QInputDialog.getInt(
                self,
                "slide rate",
                "rate:",
                value=self.slide_metadata.rate,
            )
            if ok:
                self.slide_metadata.rate = val
                self.push_slide_metadata(self.slide_metadata)

    # _________________________________________

    def tap_tempo(self) -> None:
        """Эмитить сигнал тапа для определения темпа."""
        self.signal_tap.emit()

    def reset_tap_tempo(self) -> None:
        """Эмитить сигнал сброса тап-темпо."""
        self.signal_reset_tap.emit()

    def enter_fullscreen(self) -> None:
        """Развернуть окно на весь экран."""
        self.showFullScreen()
        self.is_fullscreen = True

    def exit_fullscreen(self) -> None:
        """Вернуть окно в развёрнутый (maximized) режим."""
        self.showMaximized()
        self.is_fullscreen = False

    def toggle_fullscreen(self) -> None:
        """Переключить полноэкранный режим."""
        if self.is_fullscreen:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()

    def resizeEvent(self, event: QResizeEvent) -> None:  # pylint: disable=invalid-name
        """Пробросить изменение размера окна в отображение слайдов.

        Args:
            event: Qt-событие изменения размера.
        """
        self.logger.info("Resize")
        self.display.resizeEvent(event)

    def cancel_action(self) -> None:
        """Выйти из полноэкранного режима (действие Cancel)."""
        if self.is_fullscreen:
            self.exit_fullscreen()

    @property
    def display(self) -> Display:
        """Виджет отображения слайдов (создаётся лениво)."""
        if self._display is None:
            self._display = Display()
        return self._display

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

    def reset_beat_progress(self) -> None:
        """Эмитить команду сброса прогресса бита."""
        self.signal_timeline_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.RESET_BEAT
            )
        )

    def next_beat(self) -> None:
        """Эмитить команду перехода к следующему биту."""
        self.signal_timeline_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.NEXT_BEAT
            )
        )

    def prev_beat(self) -> None:
        """Эмитить команду перехода к предыдущему биту."""
        self.signal_timeline_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.PREV_BEAT
            )
        )

    def reset_pattern_progress(self) -> None:
        """Эмитить команду сброса прогресса паттерна."""
        self.signal_timeline_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.RESET_PATTERN
            )
        )

    def next_pattern(self) -> None:
        """Эмитить команду перехода к следующему паттерну."""
        self.signal_timeline_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.NEXT_PATTERN
            )
        )

    def prev_pattern(self) -> None:
        """Эмитить команду перехода к предыдущему паттерну."""
        self.signal_timeline_action.emit(
            BeatsStreamTimelineControlActionData(
                action=BeatsStreamTimelineControlAction.PREV_PATTERN
            )
        )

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
    def pause_on(self):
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
        if self.bpm_info_widget:
            self.bpm_info_widget.bpm_display.setValue(str(state.bpm))

    def on_signal_beats_stream_timeline_control_state(
        self, state: BeatsStreamTimelineControlStateData
    ) -> None:
        """Отобразить BPM из состояния таймлайна битов.

        Args:
            state: Состояние управления таймлайном.
        """
        if self.bpm_info_widget:
            self.bpm_info_widget.bpm_display.setValue(str(state.bpm))
