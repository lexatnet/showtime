from contextlib import contextmanager
from logging import Logger, getLogger
from pprint import pprint
from typing import Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QKeyEvent,
    QKeySequence,
    QPalette,
    QResizeEvent,
    QShortcut,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QLineEdit,
    QMainWindow,
    QStackedLayout,
    QWidget,
)

from app.lib.channel.beats_stream_control import BeatsStreamControlStateData
from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlStateData,
)
from app.lib.channel.slides_stream_control import SlidesStreamControlStateData
from app.lib.component.ui.main.spacer import Spacer
from app.lib.component.ui.main.timeline_info import TimelineInfo
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.ui.main.config import (
    MainUIMainWindowConfig,
    MainUIWidgetSizingConfig,
    MainUIWidgetStylesConfig,
    MainUIWidgetType,
)

from .beat_info import BeatInfo
from .bpm_info import BpmInfo
from .display import Display
from .grid import Grid
from .overlay import Overlay
from .slides_stream_info import SlidesStreamInfo
from .status import Status


def tags_to_text(tags: list[str]):
    return " ".join(tags)


def text_to_tags(text: str):
    return list(filter(lambda tag: len(tag) > 0, text.split(" ")))


class Color(QWidget):
    def __init__(self, color):
        super().__init__()
        self.setAutoFillBackground(True)

        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(color))
        self.setPalette(palette)


def configure_widget_palette(widget: QWidget, config: MainUIWidgetStylesConfig):
    palette = widget.palette()
    updated = False
    if config.background:
        updated = True
        color = QColor.fromString(config.background)
        palette.setColor(QPalette.ColorRole.Window, color)
        widget.setAutoFillBackground(True)

    if updated:
        widget.setPalette(palette)


def configure_widget_sizing(widget: QWidget, config: MainUIWidgetSizingConfig):
    policy = widget.sizePolicy()
    updated = False
    if config.horizontal:
        policy.setHorizontalPolicy(config.horizontal.to_qt_sizing_policy())
        updated = True

    if config.vertical:
        policy.setVerticalPolicy(config.vertical.to_qt_sizing_policy())
        updated = True

    if updated:
        widget.setSizePolicy(policy)


class MainWindow(QMainWindow):
    signal_toggle_pause = Signal()
    signal_slide_metadata = Signal(Metadata)
    signal_unset_slide_metadata = Signal()
    signal_set_slide_metadata = Signal(Metadata)
    signal_display_next_slide = Signal()
    signal_display_previous_slide = Signal()
    signal_tap = Signal()
    signal_reset_tap = Signal()

    signal_exit = Signal()

    def __init__(
        self,
        logger: Logger = getLogger(__name__),
        config: MainUIMainWindowConfig | None = None,
    ) -> None:
        super().__init__()
        self.logger = logger
        self.config = config
        self._main_layout = None
        self._overlay = None
        self._display: Display | None = None
        self._central_widget = None
        self.beat_info_widget: BeatInfo | None = None
        self.bpm_info_widget: BpmInfo | None = None
        self.slides_stream_info_widget: SlidesStreamInfo | None = None
        self._slide_metadata: Metadata | None = None
        self._grid: Grid | None = None
        self.slide: Slide | None = None
        self.is_fullscreen = False
        self._status = Status.IDLE
        self._listen_hotkeys = True

        self.signal_slide_metadata.connect(self.set_slide_metadata)
        self.signal_unset_slide_metadata.connect(lambda: self.set_slide_metadata(None))

        self.initUI()

    def initUI(self) -> None:
        self.setWindowTitle(self.main_window_title)
        self.init_main_view()

        self.create_shortcuts()
        self.showMaximized()
        # self.show()

    def init_main_view(self):
        self.main_layout.addWidget(self.display.view)
        if self.overlay:
            self.main_layout.addWidget(self.overlay)
            self.main_layout.setCurrentIndex(1)

    @property
    def main_layout(self):
        if self._main_layout is None:
            # Create a QGraphicsView and set it as the central widget
            # self._main_layout = QVBoxLayout(self.central_widget)
            self._main_layout = QStackedLayout(self.central_widget)
            self._main_layout.setContentsMargins(0, 0, 0, 0)
            self._main_layout.setStackingMode(QStackedLayout.StackingMode.StackAll)
        return self._main_layout

    @property
    def central_widget(self):
        if self._central_widget is None:
            self._central_widget = QWidget(self)
            self.setCentralWidget(self._central_widget)
        return self._central_widget

    @property
    def overlay(self):
        if self._overlay is None and self.config.overlay is not None:
            overlay = Overlay(self, config=self.config.overlay.layout)

            for widget_config in self.config.overlay.widgets:
                self.logger.info(widget_config)
                if widget_config.type == MainUIWidgetType.SPACER:
                    widget = Spacer(self)
                elif (
                    widget_config.type == MainUIWidgetType.BEAT_INFO
                    and self.beat_info_widget is None
                ):
                    widget = BeatInfo(self)
                    self.beat_info_widget = widget
                elif (
                    widget_config.type == MainUIWidgetType.BPM_INFO
                    and self.bpm_info_widget is None
                ):
                    widget = BpmInfo(self)
                    self.bpm_info_widget = widget
                elif (
                    widget_config.type == MainUIWidgetType.SLIDES_STREAM_INFO
                    and self.slides_stream_info_widget is None
                ):
                    widget = SlidesStreamInfo(self)
                    self.slides_stream_info_widget = widget

                if widget:
                    if widget_config.styles:
                        configure_widget_palette(
                            widget=widget, config=widget_config.styles
                        )
                    if widget_config.sizing:
                        configure_widget_sizing(
                            widget=widget, config=widget_config.sizing
                        )
                    overlay.addWidget(widget=widget, area_name=widget_config.area)

                self._overlay = overlay
        return self._overlay

    @property
    def grid(self):
        if self._grid is None:
            self._grid = Grid(self)
            self.main_layout.addWidget(self._grid)
            self.main_layout.setCurrentIndex(1)
            self._grid.layout.addWidget(QWidget(self), 0, 0)
            self._grid.layout.addWidget(QWidget(self), 2, 2)

        return self._grid

    # def timeline_info_widget(self) -> TimelineInfo:
    #     if self._timeline_info_widget is None:
    #         self._timeline_info_widget = TimelineInfo(self)
    #         self.grid.layout.addWidget(self._timeline_info_widget, 3, 0)
    #     return self._timeline_info_widget

    def toggle_listen_hotkeys(self):
        self._listen_hotkeys = not self._listen_hotkeys

    def keyPressEvent(self, event: QKeyEvent):
        self.logger.info("key pressed")
        if not self._listen_hotkeys:
            self.logger.info("hotkeys disabled")
            return

        if event.key() == Qt.Key.Key_T:
            self.tag_slide()

        if event.key() == Qt.Key.Key_V:
            self.vote_slide()

        if event.key() == Qt.Key.Key_B:
            self.tap_tempo()

        if event.key() == Qt.Key.Key_R:
            self.reset_tap_tempo()

        if event.key() == Qt.Key.Key_Space:
            self.logger.info("space pressed")
            self.toggle_pause()

        return super().keyPressEvent(event)

    def tag_slide(self) -> None:
        if self.slide_metadata is None:
            self.logger.warning("cant tag  missing metadata")
            return

        with self.pause_on():
            text, ok = QInputDialog.getText(
                self,
                "slide tags",
                "tags:",
                echo=QLineEdit.EchoMode.Normal,
                text=tags_to_text(
                    self.slide_metadata.tags if self.slide_metadata.tags else []
                ),
            )
            if ok:
                self.slide_metadata.tags = text_to_tags(text)
                self.push_slide_metadata(self.slide_metadata)

    def vote_slide(self) -> None:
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
        self.signal_tap.emit()

    def reset_tap_tempo(self) -> None:
        self.signal_reset_tap.emit()

    def enter_fullscreen(self) -> None:
        self.showFullScreen()
        self.is_fullscreen = True

    def exit_fullscreen(self) -> None:
        self.showMaximized()
        self.is_fullscreen = False

    def toggle_fullscreen(self) -> None:
        if self.is_fullscreen:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()

    def resizeEvent(self, event: QResizeEvent) -> None:
        self.logger.info("Resize")
        self.display.resizeEvent(event)

    def create_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+F"), self, self.toggle_fullscreen)

        QShortcut(QKeySequence.StandardKey.Cancel, self, self.cancel_action)

        QShortcut(
            QKeySequence.StandardKey.MoveToNextChar, self, self.display_next_slide
        )

        QShortcut(
            QKeySequence.StandardKey.MoveToPreviousChar,
            self,
            self.display_previous_slide,
        )

    def cancel_action(self) -> None:
        if self.is_fullscreen:
            self.exit_fullscreen()

    @property
    def display(self):
        if self._display is None:
            self._display = Display()
        return self._display

    def display_slide(self, slide: Slide) -> None:
        self.slide = slide
        self.display.display_slide(slide)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.signal_exit.emit()
        return super().closeEvent(event)

    def toggle_pause(self) -> None:
        self.signal_toggle_pause.emit()

    def display_next_slide(self) -> None:
        self.signal_display_next_slide.emit()

    def display_previous_slide(self) -> None:
        self.signal_display_previous_slide.emit()

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, value: Status):
        if self._status != value:
            self._status = value
            self.setWindowTitle(self.main_window_title)

    @Slot(Status)
    def update_status(self, value) -> None:
        self.status = value

    @property
    def main_window_title(self):
        return f"Showtime({self.status})"

    @property
    def is_paused(self):
        return self.status in [Status.PAUSED, Status.IDLE]

    @contextmanager
    def pause_on(self):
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
        if self._slide_metadata is None:
            if self.slide is not None:
                self.slide_metadata = Metadata(id=self.slide.path)
            else:
                self.logger.info("slide is not available")

        return self._slide_metadata

    @slide_metadata.setter
    def slide_metadata(self, value: None | Metadata):
        if self._slide_metadata != value:
            self._slide_metadata = value

    def set_slide_metadata(self, val: None | Metadata):
        self.slide_metadata = val

    def push_slide_metadata(self, data: Metadata):
        self.signal_set_slide_metadata.emit(data)

    def on_beat(self, beat: Beat):
        if self.beat_info_widget:
            self.beat_info_widget.on_beat(beat=beat)

    def on_bpm_updated(self, bpm: float):
        if self.bpm_info_widget:
            self.bpm_info_widget.on_bpm_updated(bpm=bpm)

    def on_signal_slides_stream_control_state(
        self, state: SlidesStreamControlStateData
    ):
        if self.slides_stream_info_widget:
            self.slides_stream_info_widget.on_state(state=state)

    def on_signal_beats_stream_control_state(self, state: BeatsStreamControlStateData):
        if self.bpm_info_widget:
            self.bpm_info_widget.bpm_display.setValue(str(state.bpm))

    def on_signal_beats_stream_timeline_control_state(
        self, state: BeatsStreamTimelineControlStateData
    ):
        if self.bpm_info_widget:
            self.bpm_info_widget.bpm_display.setValue(str(state.bpm))
