""""""

import logging
import signal
import sys

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QCoreApplication

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication
from wakepy import keep

from app.lib.args import ArgNamespace, parse_args
from app.lib.config.config import Config
from app.lib.host import Host
from app.lib.log import setup_logger
from app.lib.save_pid import save_pid

# class MainWindow(QMainWindow):

#     def __init__(self):
#         super().__init__()

#         widget = QWidget()
#         self.setCentralWidget(widget)

#         layout = QVBoxLayout(widget)

#         self.text = QLabel("The answer is 42.")
#         layout.addWidget(self.text, alignment=Qt.AlignmentFlag.AlignCenter)

#         async_trigger = QPushButton(text="What is the question?")
#         async_trigger.clicked.connect(lambda: asyncio.ensure_future(self.set_text()))
#         layout.addWidget(async_trigger, alignment=Qt.AlignmentFlag.AlignCenter)

#     async def set_text(self):
#         await asyncio.sleep(1)
#         self.text.setText("What do you get if you multiply six by nine?")


def create_app(gui: bool = True):
    if gui:
        # return QApplication(sys.argv)
        return QApplication()
    return QCoreApplication()


def get_sigint_handler(app: QCoreApplication, logger):
    def sigint_handler(signum, frame):
        logger.info("SIGINT received. Shutting down application.")
        app.quit()  # Gracefully quit the Qt application

    return sigint_handler


def main(args: ArgNamespace):
    setup_logger(level=args.logging_level.to_logging_level())
    save_pid()
    logger = logging.getLogger(__name__)
    config = Config(args)

    app = create_app(args.gui)
    # Register the SIGINT handler
    signal.signal(signal.SIGINT, get_sigint_handler(app=app, logger=logger))
    host = Host(config=config, app=app)
    host.run()
    sys.exit(app.exec())


if __name__ == "__main__":
    with keep.presenting():
        main(args=parse_args())
