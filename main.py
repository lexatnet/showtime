import sys
import random
import argparse
import os
from collections import namedtuple


from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QApplication,
    QMessageBox,
    QWidget,
    QVBoxLayout,
    QGraphicsPixmapItem,
    QGraphicsView,
    QGraphicsScene,
    QProgressBar,
)
from PySide6.QtGui import QShortcut, QKeySequence, QImage, QPixmap, QColor

ArgNamespace = namedtuple("ArgNamespace", ["delay", "source", "slide_extensions"])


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
parser.add_argument("-d", "--delay", type=int, dest="delay", default=5, help='delay between slides in seconds')
parser.add_argument("-s", "--source", type=str, dest="source", help="folder with images")
parser.add_argument(
    "-se",
    "--slide-extensions",
    type=str,
    dest="slide_extensions",
    default=default_extensions,
    help=f'images extensions to use for slideshow default value: {' '.join(default_extensions)}'
)


def get_files(path, extensions_filter=[]):
    result = []
    ext_filter = [f".{ext}" for ext in extensions_filter]
    for folder, sub_folders, filenames in os.walk(path):
        for filename in filenames:
            if len(ext_filter) > 0 and os.path.splitext(filename)[1] not in ext_filter:
                continue
            result.append(os.path.join(folder, filename))
    return result


class Slideshow(QMainWindow):
    def __init__(self, slides, delay_sec=5):
        super().__init__()

        self.slides = slides
        self.ordered_slides = random.sample(self.slides, k=len(self.slides))
        self.delay_msec = delay_sec * 1000
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.tick_interval_msec = 100
        self.slide_ticks_count = 0

        self.is_fullscreen = False

        self.initUI()

    def initUI(self):

        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        # Create a QGraphicsView and set it as the central widget
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)

        self.progress = QProgressBar(self)

        background_color = QColor(0, 0, 0)

        self.view = QGraphicsView(self)
        self.view.setBackgroundBrush(background_color)
        layout.addWidget(self.view)

        # Create a QGraphicsScene
        self.scene = QGraphicsScene(self)
        self.view.setScene(self.scene)

        self.create_shortcuts()
        self.showMaximized()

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
        self.progress.setValue(self.get_slide_progress(slide_time_msec=slide_time_msec))

    def tick_handler(self):
        slide_time_msec = self.get_slide_time_msec()
        self.update_slide_progress(slide_time_msec=slide_time_msec)
        if slide_time_msec >= self.delay_msec:
            self.display_next_slide()

    def tick(self):
        self.slide_ticks_count += 1
        self.tick_handler()

    def start(self):
        self.timer.start(self.tick_interval_msec)

    def display_next_slide(self):
        slide = self.get_next_slide()
        self.display_slide(slide=slide)
        self.slide_ticks_count = 0

    def display_previous_slide(self):
        slide = self.get_previous_slide()
        self.display_slide(slide=slide)
        self.slide_ticks_count = 0

    def display_slide(self, slide):
        image = QImage(slide)
        if image.isNull():
            QMessageBox.information(self, "Slideshow", f"Cannot load {slide}")
            return

        pixmap = QPixmap(image)
        pixmap_item = QGraphicsPixmapItem(pixmap)

        self.scene.clear()
        self.scene.addItem(pixmap_item)

        self.scene.setSceneRect(0, 0, pixmap.width(), pixmap.height())

        self.view.setScene(self.scene)
        self.view.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)

    def get_next_slide(self):
        slide = self.ordered_slides.pop(0)
        self.ordered_slides.append(slide)
        return slide

    def get_previous_slide(self):
        slide = self.ordered_slides.pop()
        self.ordered_slides.insert(0, slide)
        return slide

    def create_shortcuts(self):
        QShortcut(
            QKeySequence("Ctrl+F"), self, self.toggle_fullscreen
        )

        QShortcut(
            QKeySequence.StandardKey.Cancel, self, self.cancel_action
        )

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
        # self.showNormal()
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
    app = QApplication(sys.argv)
    slides = get_files(path=args.source, extensions_filter=args.slide_extensions)
    slideshow = Slideshow(slides=slides, delay_sec=args.delay)
    slideshow.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
