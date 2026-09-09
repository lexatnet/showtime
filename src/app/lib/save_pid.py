"""Сохранение PID процесса в файл (для управления из скриптов)."""

import logging
import os

logger = logging.getLogger(__name__)


def save_pid(filename="pidfile.pid") -> None:
    """Получить PID текущего процесса и записать его в файл.

    Args:
        filename: путь к файлу, куда записывается PID.
    """
    pid = os.getpid()
    try:
        with open(filename, "w", encoding="utf-8") as f:
            f.write(str(pid))
        logger.info("PID %s saved to %s", pid, filename)
    except IOError as e:
        logger.error("Error writing PID to file %s due to %s", filename, e)
