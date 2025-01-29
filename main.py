from collections import namedtuple
from enum import StrEnum
import argparse
import logging
import os
import random
import sys

from wakepy import keep

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QTimer, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QMainWindow,
    QApplication,
    QWidget,
    QVBoxLayout,
    QGraphicsPixmapItem,
    QGraphicsView,
    QGraphicsScene,
    QProgressBar,
    QGraphicsOpacityEffect,
)

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QShortcut, QKeySequence, QImage, QPixmap, QColor


class LoggingLevel(StrEnum):
    ERROR = "error"
    INFO = "info"
    DEBUG = "debug"

    def to_logging_level(self):
        mapping = {
            "error": logging.ERROR,
            "info": logging.INFO,
            "debug": logging.DEBUG,
        }
        return mapping[self.value]


def setup_logger(level=logging.ERROR):
    logging.basicConfig(stream=sys.stdout, level=level)


ArgNamespace = namedtuple(
    "ArgNamespace",
    ["delay", "source", "slide_extensions", "slide_progress", "slideshow_progress"],
)


parser = argparse.ArgumentParser(
    prog="Slideshow",
    description="shows images from folders in random order",
    epilog="https://gitflic.ru/project/fract4lex/python-qt-slideshow",
)
default_extensions = [
    "jpg",
    "jpeg",
    "png",
    "gif",
    "bmp",
    "tiff",
    "tif",
]
parser.add_argument(
    "-d",
    "--delay",
    type=int,
    dest="delay",
    default=5,
    help="delay between slides in seconds",
)
parser.add_argument(
    "-p",
    "--slide-progress",
    dest="slide_progress",
    default=False,
    help="show slide progress",
    action="store_true",
)
parser.add_argument(
    "-c",
    "--slideshow-progress",
    dest="slideshow_progress",
    default=False,
    help="countdown for of total slides in slideshow are shown",
    action="store_true",
)
parser.add_argument(
    "-s", "--source", type=str, dest="source", help="folder with images"
)
parser.add_argument(
    "-se",
    "--slide-extensions",
    type=str,
    dest="slide_extensions",
    default=default_extensions,
    help=f"images extensions to use for slideshow default value: {' '.join(default_extensions)}",
)
parser.add_argument(
    "--log",
    dest="logging_level",
    default="error",
    choices=[i.value for i in LoggingLevel],
    type=LoggingLevel,
    help=(
        "logging level,"
        " error - logging errors only,"
        " info - logging general information"
        " debug - logging detailed information for debug application"
    ),
)


def get_files(path, extensions_filter=[]):
    result = []
    ext_filter = [f".{ext}" for ext in extensions_filter]
    # pylint: disable-next=unused-variable
    for folder, sub_folders, filenames in os.walk(path):
        for filename in filenames:
            if len(ext_filter) > 0 and os.path.splitext(filename)[1] not in ext_filter:
                continue
            result.append(os.path.join(folder, filename))
    return result


class Slideshow(QMainWindow):
    def __init__(
        self,
        slides,
        delay_sec=5,
        slide_progress=False,
        slideshow_progress=False,
        logger=logging.getLogger(__name__),
    ):
        super().__init__()

        self.slides = slides
        self.ordered_slides = random.sample(self.slides, k=len(self.slides))
        self.slide_progress = slide_progress
        self.slideshow_progress = slideshow_progress
        self.logger = logger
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

        self.initUI()

    def initUI(self):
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

    def init_slide_progress(self):
        self.progress = QProgressBar(self)
        self.overlay_layout.addWidget(self.progress)

    def init_slideshow_meter(self):
        self.meter = QProgressBar(self)
        self.meter.setFormat("%v/%m")
        self.meter.setMinimum(0)
        self.meter.setMaximum(len(self.ordered_slides))
        self.overlay_layout.addWidget(self.meter)

    @property
    def overlay_widget(self):
        if self._overlay_widget is None:
            self._overlay_widget = QWidget(self)
            self._overlay_widget.setMinimumHeight(60)

            op = QGraphicsOpacityEffect(self)
            op.setOpacity(0.5)
            self._overlay_widget.setGraphicsEffect(op)
            # self._overlay_widget.setAutoFillBackground(True)
        return self._overlay_widget

    @property
    def overlay_layout(self):
        if self._overlay_layout is None:
            self._overlay_layout = QVBoxLayout(self.overlay_widget)
            self._overlay_layout.setContentsMargins(0, 0, 0, 0)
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

    def tick(self):
        self.slide_ticks_count += 1
        self.tick_handler()

    def start(self):
        self.logger.info("start slidedeshow")
        self.timer.start(self.tick_interval_msec)

    def display_current_slide(self):
        slide = self.ordered_slides[self.current_slide_index]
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
        self.current_slide_index = (self.current_slide_index + 1) % len(
            self.ordered_slides
        )

    def set_previous_slide(self):
        self.current_slide_index = (
            len(self.ordered_slides) + self.current_slide_index - 1
        ) % len(self.ordered_slides)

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


def main():
    args: ArgNamespace = parser.parse_args()
    setup_logger(level=args.logging_level.to_logging_level())
    logger = logging.getLogger(__name__)
    logger.info("initializing application")
    app = QApplication(sys.argv)
    slides = get_files(path=args.source, extensions_filter=args.slide_extensions)
    if len(slides) == 0:
        print(f"slides not found in {args.source}")
    else:
        slideshow = Slideshow(
            slides=slides,
            delay_sec=args.delay,
            slide_progress=args.slide_progress,
            slideshow_progress=args.slideshow_progress,
            logger=logger,
        )

        slideshow.start()
        sys.exit(app.exec())


if __name__ == "__main__":
    with keep.presenting():
        main()
