"""Точка входа showtime: сборка приложения и запуск хоста."""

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


def create_app(gui: bool = True):
    """Создать Qt-приложение: GUI-вариант или консольный (без GUI).

    Args:
        gui: создать ``QApplication`` (True) либо ``QCoreApplication``.
    """
    if gui:
        return QApplication()
    return QCoreApplication()


def get_sigint_handler(app: QCoreApplication, logger):
    """Построить обработчик SIGINT, аккуратно завершающий Qt-цикл.

    Args:
        app: Qt-приложение, чей ``quit`` вызывается по сигналу.
        logger: логгер для записи факта получения SIGINT.
    """

    def sigint_handler(_signum, _frame) -> None:
        """Записать событие и корректно завершить Qt-приложение."""
        logger.info("SIGINT received. Shutting down application.")
        app.quit()

    return sigint_handler


def main(args: ArgNamespace) -> None:
    """Настроить логирование и запустить хост со сконфигурированными компонентами.

    Args:
        args: разобранные аргументы командной строки.
    """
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
