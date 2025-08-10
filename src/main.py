import sys
import logging
from wakepy import keep


# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QApplication,
)

from app.args import ArgNamespace, parse_args
from app.core import Core
from app.config.config import Config
from app.log import setup_logger

# import signal
# def sigint_handler(signal, frame):
#     print('Interrupted')
#     sys.exit(0)

# signal.signal(signal.SIGINT, sigint_handler)


def main(args: ArgNamespace):
    setup_logger(level=args.logging_level.to_logging_level())
    logger = logging.getLogger(__name__)
    config = Config(args)
    app = QApplication(sys.argv)
    core = Core(config=config)
    core.run()
    sys.exit(app.exec())
    # try:
    #     core.run()
    #     sys.exit(app.exec())
    # except KeyboardInterrupt:
    #     print("KeyboardInterrupt caught! Exiting gracefully.")
    #     # Perform any necessary cleanup here before exiting
    #     sys.exit(0)


if __name__ == "__main__":
    with keep.presenting():
        main(args=parse_args())
