from enum import StrEnum
from logging import Logger, getLogger
from typing import List
from typing import Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QTimer, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QGraphicsPixmapItem,
    QGraphicsView,
    QGraphicsScene,
    QProgressBar,
    QGraphicsOpacityEffect,
    QInputDialog,
    QLineEdit,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QShortcut, QKeySequence, QImage, QPixmap, QColor

from app.lib.metadata import Metadata
from dataclasses import dataclass
from dataclasses import asdict as dc_asdict
from contextlib import contextmanager

from app.lib.utils import tags_to_text, text_to_tags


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
    logger: Logger
    metadata: Optional[Metadata] = (None,)

    def asdict(self):
        return dc_asdict(self)


class Slideshow(QMainWindow):
    def __init__(
        self,
        slides: List[str],
        delay_sec=5,
        slide_progress=False,
        slideshow_progress=False,
        overlay_width_rate=0.2,
        overlay_opacity=0.2,
        logger=getLogger(__name__),
        metadata: Metadata = None,
    ):
        super().__init__()

        self.slides = slides
        self.slide_progress = slide_progress
        self.slideshow_progress = slideshow_progress
        self.overlay_width_rate = overlay_width_rate
        self.overlay_opacity = overlay_opacity
        self.logger = logger
        self.metadata = metadata

        self.delay_msec = delay_sec * 1000
        self.tick_interval_msec = 100
        self.slide_ticks_count = 0
        self.current_slide_index = 0

        self._main_layout = None
        self._scene = None
        self._view = None
        self._central_widget = None
        self._overlay_widget = None
        self._overlay_layout = None
        self.progress = None
        self.meter = None
        self.is_fullscreen = False
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.status = Status.IDLE
        self._listen_hotkeys = True

        self.initUI()

    def initUI(self):
        self.setWindowTitle("Slideshow")
        self.init_main_view()

        if self.slide_progress:
            self.init_slide_progress()

        if self.slideshow_progress:
            self.init_slideshow_meter()

        self.create_shortcuts()
        self.showMaximized()
        self.display_current_slide()

    def init_main_view(self):
        self.main_layout.addWidget(self.view)
        self.view.setScene(self.scene)

    @property
    def view(self):
        if self._view is None:
            background_color = QColor(0, 0, 0)
            self._view = QGraphicsView(self)
            # self._view.setStyleSheet("""
            #         border: 1px solid green;
            #         """)
            self._view.setBackgroundBrush(background_color)
        return self._view

    @property
    def scene(self):
        if self._scene is None:
            # Create a QGraphicsScene
            self._scene = QGraphicsScene(self)
        return self._scene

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
        self.logger.info("Resize")
        self.view.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)
        self.overlay_apply_styles()

    def init_slide_progress(self):
        self.progress = QProgressBar(self)
        self.overlay_layout.addWidget(self.progress)

    def init_slideshow_meter(self):
        self.meter = QProgressBar(self)
        self.meter.setFormat("%v/%m")
        self.meter.setMinimum(0)
        self.meter.setMaximum(len(self.slides))
        self.overlay_layout.addWidget(self.meter)

    def overlay_apply_styles(self):
        if not self._overlay_widget:
            return
        self._overlay_widget.setMinimumHeight(60)
        self._overlay_widget.setMinimumWidth(
            self.size().width() * self.overlay_width_rate
        )

        self._overlay_widget.setStyleSheet(
            """
            background-color:white;
        """
        )
        op = QGraphicsOpacityEffect(self)
        op.setOpacity(self.overlay_opacity)
        self._overlay_widget.setGraphicsEffect(op)

    @property
    def overlay_widget(self):
        if self._overlay_widget is None:
            self._overlay_widget = QWidget(self)
            self.overlay_apply_styles()

        return self._overlay_widget

    @property
    def overlay_layout(self):
        if self._overlay_layout is None:
            self._overlay_layout = QVBoxLayout(self.overlay_widget)
            self._overlay_layout.setContentsMargins(5, 5, 5, 5)
        return self._overlay_layout

    def update_slideshow_meter(self):
        if self.meter:
            self.meter.setValue(self.current_slide_index + 1)

    def get_slide_time_msec(self):
        return self.tick_interval_msec * self.slide_ticks_count

    def get_slide_progress(self, slide_time_msec=None):
        if slide_time_msec is None:
            slide_time_msec = self.get_slide_time_msec()
        progress = (slide_time_msec / self.delay_msec) * 100

        if progress < 100:
            return progress
        return 100

    def update_slide_progress(self, slide_time_msec=None):
        if slide_time_msec is None:
            slide_time_msec = self.get_slide_time_msec()
        if self.progress:
            self.progress.setValue(
                self.get_slide_progress(slide_time_msec=slide_time_msec)
            )

    def tick_handler(self):
        slide_time_msec = self.get_slide_time_msec()
        self.update_slide_progress(slide_time_msec=slide_time_msec)
        self.update_slideshow_meter()
        if slide_time_msec >= self.delay_msec:
            self.display_next_slide()
            self.setWindowTitle(self.main_window_title)

    def tick(self):
        if self.status == Status.IN_PROGRESS:
            self.slide_ticks_count += 1
            self.tick_handler()

    def start(self):
        self.logger.info("start slidedeshow")
        self.timer.start(self.tick_interval_msec)
        self.status = Status.IN_PROGRESS
        self.setWindowTitle(self.main_window_title)

    def toggle_pause(self):
        self.logger.info(f"toggle pause current status({self.status})")
        if self.status == Status.IN_PROGRESS:
            self.status = Status.PAUSED
            self.setWindowTitle(self.main_window_title)
        elif self.status == Status.PAUSED:
            self.status = Status.IN_PROGRESS
            self.setWindowTitle(self.main_window_title)
        self.logger.info(f"toggle pause status changed to({self.status})")

    @property
    def is_paused(self):
        return self.status == Status.PAUSED

    @property
    def main_window_title(self):
        return f"Slideshow({self.status})"

    def display_current_slide(self):
        slide = self.slides[self.current_slide_index]
        self.display_slide(slide=slide)

    def display_next_slide(self):
        self.logger.info("display next slide")
        self.set_next_slide()
        self.display_current_slide()
        self.slide_ticks_count = 0

    def display_previous_slide(self):
        self.set_previous_slide()
        self.display_current_slide()
        self.slide_ticks_count = 0

    def display_slide(self, slide):
        self.logger.info("Display slide %s", slide)
        image = QImage(slide)
        if image.isNull():
            self.logger.info("Cannot load %s", slide)
            return

        pixmap = QPixmap(image)
        self.logger.info("image width=%s  height=%s", pixmap.width(), pixmap.height())
        pixmap_item = QGraphicsPixmapItem(pixmap)

        self.logger.info("clear scene")
        self.scene.clear()
        self.logger.info("add slide on scene")
        self.scene.addItem(pixmap_item)
        self.logger.info("set scene size")
        self.scene.setSceneRect(0, 0, pixmap.width(), pixmap.height())

        # self.view.setScene(self.scene)
        self.logger.info("fit scene in view")
        self.view.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)

    def set_next_slide(self):
        self.current_slide_index = (self.current_slide_index + 1) % len(self.slides)

    def set_previous_slide(self):
        self.current_slide_index = (
            len(self.slides) + self.current_slide_index - 1
        ) % len(self.slides)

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
        self.logger.info("key pressed")
        if not self._listen_hotkeys:
            self.logger.info("hotkeys disabled")
            return

        if event.key() == Qt.Key.Key_T:
            self.tag_slide()

        if event.key() == Qt.Key.Key_Space:
            self.logger.info("space pressed")
            self.toggle_pause()

        return super().keyPressEvent(event)

    def tag_slide(self):
        if self.metadata is None:
            self.logger.info("tagging not available without metadata option")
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
