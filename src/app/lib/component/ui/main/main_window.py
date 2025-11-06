from contextlib import contextmanager
from logging import Logger, getLogger

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QShortcut, QKeySequence

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QStackedLayout,
    QInputDialog,
    QLineEdit,
    QMainWindow,
)

from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide


from .overlay import Overlay
from .display import Display
from .grid import Grid
from .status import Status


def tags_to_text(tags: list[str]):
    return " ".join(tags)


def text_to_tags(text: str):
    return list(filter(lambda tag: len(tag) > 0, text.split(" ")))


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
    ):
        super().__init__()
        self.logger = logger
        self._main_layout = None
        self._overlay_layout = None
        self._display = None
        self._central_widget = None
        self._overlay_widget = None
        self._slide_metadata = None
        self._grid = None
        self.slide: Slide | None = None
        self.is_fullscreen = False
        self._status = Status.IDLE
        self._listen_hotkeys = True

        self.signal_slide_metadata.connect(self.set_slide_metadata)
        self.signal_unset_slide_metadata.connect(lambda: self.set_slide_metadata(None))

        self.initUI()

    def initUI(self):
        self.setWindowTitle()
        self.init_main_view()

        self.create_shortcuts()
        self.showMaximized()
        # self.show()

    def init_main_view(self):
        self.main_layout.addWidget(self.display.view)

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
    def grid(self):
        if self._grid is None:
            self._grid = Grid(self)
            self.main_layout.addWidget(self._grid)
            self.main_layout.setCurrentIndex(1)
        return self._grid

    @property
    def overlay_widget(self):
        if self._overlay_widget is None:
            self._overlay_widget = Overlay(self)
            self.grid.layout.addWidget(self._overlay_widget, 0, 0)
            self.grid.layout.addWidget(QWidget(self), 4, 4)
        return self._overlay_widget

    def toggle_listen_hotkeys(self):
        self._listen_hotkeys = not self._listen_hotkeys

    def keyPressEvent(self, event):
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

    def tag_slide(self):
        if self.slide_metadata is None:
            self.logger.warning("cant tag  missing metadata")
            return

        with self.pause_on():
            text, ok = QInputDialog.getText(
                self,
                "slide tags",
                "tags:",
                echo=QLineEdit.EchoMode.Normal,
                text=tags_to_text(self.slide_metadata.tags),
            )
            if ok:
                self.slide_metadata.tags = text_to_tags(text)
                self.push_slide_metadata(self.slide_metadata)

    def vote_slide(self):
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

    def tap_tempo(self):
        self.signal_tap.emit()

    def reset_tap_tempo(self):
        self.signal_reset_tap.emit()

    def enter_fullscreen(self):
        self.showFullScreen()
        self.is_fullscreen = True

    def exit_fullscreen(self):
        self.showMaximized()
        self.is_fullscreen = False

    def toggle_fullscreen(self):
        if self.is_fullscreen:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()

    def resizeEvent(self, event):
        self.logger.info("Resize")
        self.display.resizeEvent(event)

    def create_shortcuts(self):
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

    def cancel_action(self):
        if self.is_fullscreen:
            self.exit_fullscreen()

    @property
    def display(self):
        if self._display is None:
            self._display = Display()
        return self._display

    def display_slide(self, slide: Slide):
        self.slide = slide
        self.display.display_slide(slide)

    def closeEvent(self, event):
        self.signal_exit.emit()
        return super().closeEvent(event)

    def toggle_pause(self):
        self.signal_toggle_pause.emit()

    def display_next_slide(self):
        self.signal_display_next_slide.emit()

    def display_previous_slide(self):
        self.signal_display_previous_slide.emit()

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, value: Status):
        if self._status != value:
            self._status = value
            self.setWindowTitle()

    @Slot(Status)
    def update_status(self, value):
        self.status = value

    @Slot(int)
    def beat_progress_updated(self, value: int):
        self.overlay_widget.beat_progress_updated(value)

    @Slot(int)
    def pattern_progress_updated(self, value: int):
        self.overlay_widget.pattern_progress_updated(value)

    @Slot(int)
    def bpm_updated(self, value: int):
        self.overlay_widget.bpm_updated(value)

    @property
    def main_window_title(self):
        return f"Showtime({self.status})"

    def setWindowTitle(self):
        super().setWindowTitle(self.main_window_title)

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
    def slide_metadata(self) -> Metadata:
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
