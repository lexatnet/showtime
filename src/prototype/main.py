import sys
import logging
from lib.host.core import Core


logging.basicConfig(stream=sys.stdout, level=logging.DEBUG)

logger = logging.getLogger(__name__)


def main():
    core = Core()
    core.run()


if __name__ == "__main__":
    main()
