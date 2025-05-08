from enum import StrEnum
import logging
from typing import List
from typing import Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QInputDialog,
    QLineEdit,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QShortcut, QKeySequence

from app.lib.metadata import Metadata
from dataclasses import dataclass
from dataclasses import asdict as dc_asdict
from contextlib import contextmanager

from app.lib.utils import tags_to_text, text_to_tags
from app.ui.display import Display
from app.ui.overlay import Overlay


class Status(StrEnum):
    IDLE = "idle"
    IN_PROGRESS = "in-progress"
    PAUSED = "paused"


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
    def __init__(
        self,
    ):
        super().__init__()

        self._main_layout = None
        self._display = None
        self._central_widget = None
        self._overlay_widget = None
        self.is_fullscreen = False
        self.status = Status.IDLE
        self._listen_hotkeys = True

        self.initUI()

    def initUI(self):
        self.setWindowTitle("Slideshow")
        self.init_main_view()

        self.create_shortcuts()
        self.showMaximized()

    def init_main_view(self):
        self.main_layout.addWidget(self.display.view)

    @property
    def main_layout(self):
        if self._main_layout is None:
            # Create a QGraphicsView and set it as the central widget
            self._main_layout = QVBoxLayout(self.central_widget)
            self._main_layout.setContentsMargins(0, 0, 0, 0)
        return self._main_layout

    @property
    def central_widget(self):
        if self._central_widget is None:
            self._central_widget = QWidget(self)
            self.setCentralWidget(self._central_widget)
        return self._central_widget

    def resizeEvent(self, event):
        logger.info("Resize")
        self.display.resizeEvent(event)

    @property
    def overlay_widget(self):
        if self._overlay_widget is None:
            self._overlay_widget = Overlay(self)
        return self._overlay_widget

    def get_slide_time_msec(self):
        return self.tick_interval_msec * self.slide_ticks_count

    def toggle_pause(self):
        logger.info(f"toggle pause current status({self.status})")
        if self.status == Status.IN_PROGRESS:
            self.status = Status.PAUSED
            self.setWindowTitle(self.main_window_title)
        elif self.status == Status.PAUSED:
            self.status = Status.IN_PROGRESS
            self.setWindowTitle(self.main_window_title)
        logger.info(f"toggle pause status changed to({self.status})")

    @property
    def is_paused(self):
        return self.status == Status.PAUSED

    @property
    def main_window_title(self):
        return f"Slideshow({self.status})"

    def create_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+F"), self, self.toggle_fullscreen)

        QShortcut(QKeySequence.StandardKey.Cancel, self, self.cancel_action)

        # QShortcut(
        #     QKeySequence.StandardKey.MoveToNextChar, self, self.display_next_slide
        # )

        # QShortcut(
        #     QKeySequence.StandardKey.MoveToPreviousChar,
        #     self,
        #     self.display_previous_slide,
        # )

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

    def cancel_action(self):
        if self.is_fullscreen:
            self.exit_fullscreen()

    def toggle_listen_hotkeys(self):
        self._listen_hotkeys = not self._listen_hotkeys

    def keyPressEvent(self, event):
        logger.info("key pressed")
        if not self._listen_hotkeys:
            logger.info("hotkeys disabled")
            return

        if event.key() == Qt.Key.Key_T:
            self.tag_slide()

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

    # _________________________________________

    @property
    def display(self):
        if self._display is None:
            self._display = Display()
        return self._display

    def display_slide(self, slide):
        self.display.display_slide(slide)
