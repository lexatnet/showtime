from app.args import ArgNamespace, parse_args
from app.core import Core
import sys
from app.core.config.config import Config
from app.log import setup_logger
from wakepy import keep
import logging

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
)


def main(args: ArgNamespace):
    setup_logger(level=args.logging_level.to_logging_level())
    logger = logging.getLogger(__name__)
    config = Config(args)
    app = QApplication(sys.argv)
    core = Core(config=config)
    core.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    with keep.presenting():
        main(args=parse_args())
