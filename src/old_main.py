import logging

import sys

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
)

from wakepy import keep
from app import parse_args, ArgNamespace
from app.lib import get_files
from app.lib.metadata import Metadata
from app.lib.order import Order
from app.log import setup_logger
from app.ui.main_window import MainWindow, SlideshowParams


def main(args: ArgNamespace):
    setup_logger(level=args.logging_level.to_logging_level())
    logger = logging.getLogger(__name__)
    logger.info("initializing application")
    app = QApplication(sys.argv)
    slides = get_files(path=args.source, extensions_filter=args.slide_extensions)
    if len(slides) == 0:
        print(f"slides not found in {args.source}")
        sys.exit(1)
    else:
        ordered_slides = Order(args.order).order_slides(slides=slides)

        slideshow_params = SlideshowParams(
            slides=ordered_slides,
            delay_sec=args.delay,
            slide_progress=args.slide_progress,
            slideshow_progress=args.slideshow_progress,
            overlay_width_rate=args.overlay_width,
            overlay_opacity=args.overlay_opacity,
            logger=logger,
        )
        if args.metadata:
            slideshow_params.metadata = Metadata(file_path=args.metadata, logger=logger)

        slideshow = MainWindow(**slideshow_params.asdict())
        slideshow.start()
        sys.exit(app.exec())


if __name__ == "__main__":
    with keep.presenting():
        main(args=parse_args())
