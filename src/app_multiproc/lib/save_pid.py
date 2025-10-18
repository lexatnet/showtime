import os
import logging

logger = logging.getLogger(__name__)


def save_pid(filename="pidfile.pid"):
    """
    Gets the current process ID and saves it to a specified file.
    """
    pid = os.getpid()
    try:
        with open(filename, "w") as f:
            f.write(str(pid))
        logger.info("PID %s saved to %s", pid, filename)
    except IOError as e:
        logger.error("Error writing PID to file %s due to %s", filename, e)
