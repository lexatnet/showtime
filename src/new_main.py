from app.core import Core
import sys
from app.log import setup_logger
from wakepy import keep
import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
)

config = {
    "source": "/home/aromanov/Telegram Desktop/ChatExport_2025-01-29/photos/",
    "default_extensions": [
        "jpg",
        "jpeg",
        "png",
        "gif",
        "bmp",
        "tiff",
        "tif",
    ],
    "tick_delta": 0.1,
    "bpm": 60,
    "patterns": {
        "p1": [1, 0, 0],
        "p2": [1, 0, 0, 0],
        "p3": [1, 1, 0, 0],
        "p4": [1, 0, 1, 0],
    },
    "filter": {
        "expression": {
            "operator": ">",
            "arguments": [
                {
                    "operator": "load_from_context",
                    "arguments": ["beat.pattern_accent"],
                },
                0,
            ],
        }
    },
    "timeline": {"flow": ["p1", "p2", "p3", "p4"]},
}


def main():
    setup_logger(level=logging.INFO)
    app = QApplication(sys.argv)
    core = Core(config=config)
    core.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    with keep.presenting():
        main()
