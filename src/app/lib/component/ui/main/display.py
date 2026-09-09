import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QImage, QPixmap, QResizeEvent

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QWidget,
)

from app.lib.dto.component.slides_source.slide import Slide

logger = logging.getLogger(__name__)


class Display(QWidget):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._scene = None
        self._view = None

    def resizeEvent(self, event: QResizeEvent):
        logger.info("Resize")
        self.view.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    @property
    def view(self):
        if self._view is None:
            background_color = QColor(0, 0, 0)
            self._view = QGraphicsView(self)
            # self._view.setStyleSheet("""
            #         border: 1px solid green;
            #         """)
            self._view.setBackgroundBrush(background_color)
            self._view.setScene(self.scene)
            self._view.setFrameStyle(QFrame.Shape.NoFrame)

        return self._view

    @property
    def scene(self):
        if self._scene is None:
            # Create a QGraphicsScene
            self._scene = QGraphicsScene(self)
        return self._scene

    def display_slide(self, slide: Slide):
        logger.info("Display slide %s", slide)
        image = QImage(slide.path)
        if image.isNull():
            logger.info("Cannot load %s", slide)
            return

        pixmap = QPixmap(image)
        logger.info("image width=%s  height=%s", pixmap.width(), pixmap.height())
        pixmap_item = QGraphicsPixmapItem(pixmap)

        logger.info("clear scene")
        self.scene.clear()
        logger.info("add slide on scene")
        self.scene.addItem(pixmap_item)
        logger.info("set scene size")
        self.scene.setSceneRect(0, 0, pixmap.width(), pixmap.height())

        # self.view.setScene(self.scene)
        logger.info("fit scene in view")
        self.view.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
