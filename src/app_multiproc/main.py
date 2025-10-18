import logging
from wakepy import keep
from lib.save_pid import save_pid
from lib.args import ArgNamespace, parse_args
from lib.config.config import Config
from lib.log import setup_logger
from lib.host.core import Core


def main(args: ArgNamespace):
    setup_logger(level=args.logging_level.to_logging_level())
    save_pid()
    logger = logging.getLogger(__name__)
    config = Config(args)
    core = Core(config=config)
    core.run()


if __name__ == "__main__":
    with keep.presenting():
        main(args=parse_args())
