from contextlib import contextmanager
from dataclasses import dataclass
from dataclasses import asdict as dc_asdict
import logging
from typing import List
from typing import Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Slot, Signal

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QStackedLayout,
    QInputDialog,
    QLineEdit,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QShortcut, QKeySequence

from app.core.status import Status
from app.lib.metadata import Metadata, SlideMetadata


from app.lib.utils import tags_to_text, text_to_tags
from app.ui.display import Display
from app.ui.grid import Grid
from app.ui.overlay import Overlay


@dataclass
class SlideshowParams:
    slides: List[str]
    delay_sec: int
    slide_progress: bool
    slideshow_progress: bool
    overlay_width_rate: float
    overlay_opacity: float
    metadata: Optional[Metadata] = (None,)

    def asdict(self):
        return dc_asdict(self)


logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    signal_exit = Signal()
    signal_toggle_pause = Signal()
    signal_update_slide_metadata = Signal(SlideMetadata)
    signal_display_next_slide = Signal()
    signal_display_previous_slide = Signal()
    signal_tap = Signal()
    signal_reset_tap = Signal()

    def __init__(self, status):
        super().__init__()

        self._main_layout = None
        self._overlay_layout = None
        self._display = None
        self._central_widget = None
        self._overlay_widget = None
        self._grid = None
        self.is_fullscreen = False
        self._status = status

        self._listen_hotkeys = True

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
        logger.info("key pressed")
        if not self._listen_hotkeys:
            logger.info("hotkeys disabled")
            return

        if event.key() == Qt.Key.Key_T:
            self.tag_slide()

        if event.key() == Qt.Key.Key_B:
            self.tap_tempo()

        if event.key() == Qt.Key.Key_R:
            self.reset_tap_tempo()

        if event.key() == Qt.Key.Key_Space:
            logger.info("space pressed")
            self.toggle_pause()

        return super().keyPressEvent(event)

    def tag_slide(self):
        if self.metadata is None:
            logger.info("tagging not available without metadata option")
            return

        with self.pause_on():
            slide_tags = self.metadata.get_slide_tags(
                slide_id=self.slides[self.current_slide_index]
            )

            text, ok = QInputDialog.getText(
                self,
                "slide tags",
                "tags:",
                QLineEdit.Normal,
                tags_to_text(slide_tags),
            )
            if ok:
                slide_tags = text_to_tags(text)
                self.metadata.set_slide_tags(
                    slide_id=self.slides[self.current_slide_index], tags=slide_tags
                )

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
        logger.info("Resize")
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

    def display_slide(self, slide):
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
        return f"Slideshow({self.status})"

    def setWindowTitle(self):
        super().setWindowTitle(self.main_window_title)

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
