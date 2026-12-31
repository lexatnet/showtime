"""Аргументы командной строки showtime: парсер и значения по умолчанию."""

import argparse
import os
import sys
from typing import Protocol

from ..version import get_version
from .logging_level import LoggingLevel

application_executable = sys.argv[0]
application_folder = os.path.dirname(application_executable)

default_config_path = os.path.join(application_folder, "showtime-config.json")

default_metadata_path = os.path.join(application_folder, "showtime-metadata.json")

DEFAULT_LOGGING_LEVEL = "error"


class SmartFormatter(argparse.HelpFormatter):
    """HelpFormatter, поддерживающий сырые многострочные описания.

    Текст описания, начинающийся с ``R|``, выводится как есть — каждая
    строка становится отдельной строкой подсказки, без переноса.
    """

    # pylint: disable-next=protected-access
    def _split_lines(self, text, width):  # pylint: disable=unused-argument
        if text.startswith("R|"):
            return text[2:].splitlines()
        # намеренное обращение к приватному методу стандартного
        # HelpFormatter — это документированный хук переопределения
        return argparse.HelpFormatter._split_lines(
            self, text, width
        )  # pylint: disable=protected-access


class ArgNamespace(Protocol):
    """Атрибуты результата ``parse_args`` (как у argparse.Namespace)."""

    config_file_path: str
    logging_level: LoggingLevel
    gui: bool
    edit: bool
    calibrate: bool
    bundle: str | None
    allow_code: bool
    no_scripts: bool
    consent: list[str] | None


parser = argparse.ArgumentParser(
    prog="Showtime",
    description="shows images from folders",
    epilog="https://gitflic.ru/project/fract4lex/showtime",
    formatter_class=SmartFormatter,
)

parser.add_argument(
    "--version",
    action="version",
    version=f"%(prog)s {get_version()}",
    help="show program version and exit",
)

default_extensions = [
    "jpg",
    "jpeg",
    "png",
    "gif",
    "bmp",
    "tiff",
    "tif",
]

parser.add_argument(
    "-c",
    "--config",
    type=str,
    dest="config_file_path",
    help=(f"R|(default value: {default_config_path})\npath to configuration file"),
    default=default_config_path,
)


parser.add_argument(
    "-m",
    "--metadata",
    type=str,
    dest="metadata",
    help=(
        f"R|(default value: {default_metadata_path})\n"
        "path to json file to store/load slides metadata"
    ),
    default=default_metadata_path,
)

parser.add_argument(
    "--log",
    dest="logging_level",
    default=DEFAULT_LOGGING_LEVEL,
    choices=[i.value for i in LoggingLevel],
    type=LoggingLevel,
    help=(
        f"R|(default value: {DEFAULT_LOGGING_LEVEL})\n"
        "logging level:\n"
        " error - logging errors only,\n"
        " warning - logging errors and warnings only,\n"
        " info - logging general information\n"
        " debug - logging detailed information for debug application\n"
    ),
)

parser.add_argument(
    "-ng",
    "--no-gui",
    dest="gui",
    default=True,
    help="run with gui",
    action="store_false",
)

parser.add_argument(
    "-e",
    "--edit",
    dest="edit",
    default=False,
    help="open the configuration schema editor instead of running the app",
    action="store_true",
)

parser.add_argument(
    "--calibrate",
    dest="calibrate",
    default=False,
    help=(
        "measure the audio capture latency by click loopback and save the "
        "profile next to the config file (needs a real capture source)"
    ),
    action="store_true",
)

parser.add_argument(
    "--bundle",
    type=str,
    dest="bundle",
    default=None,
    help=(
        "R|path to a shareable bundle folder (config.json + metadata.json +\n"
        "slides); same as passing the folder to -c"
    ),
)

parser.add_argument(
    "--allow-code",
    dest="allow_code",
    default=False,
    help=(
        "run code files from the config/bundle without asking "
        "(non-interactive runs); --no-scripts still wins"
    ),
    action="store_true",
)

parser.add_argument(
    "--no-scripts",
    dest="no_scripts",
    default=False,
    help=(
        "run without any user scripts: hook expressions, hook files and "
        "shortcut scripts are not executed"
    ),
    action="store_true",
)

parser.add_argument(
    "--consent",
    dest="consent",
    nargs="+",
    metavar="ACTION",
    default=None,
    help=(
        "R|manage remembered code-consent decisions:\n"
        " list - show them\n"
        " forget <path|all> - drop the decision for a config path or all"
    ),
)


# parser.add_argument(
#     "-p",
#     "--port",
#     type=create_restricted_int(1111, 2222),
#     dest="port",
#     default=1111,
#     help="listen port",
# )


def parse_args() -> ArgNamespace:
    return parser.parse_args()


# ____________________________________________________

# from app.lib.order import OrderStrategy

# parser.add_argument(
#     "-d",
#     "--delay",
#     type=int,
#     dest="delay",
#     default=5,
#     help="delay between slides in seconds",
# )
# parser.add_argument(
#     "-p",
#     "--slide-progress",
#     dest="slide_progress",
#     default=False,
#     help="show slide progress",
#     action="store_true",
# )

# parser.add_argument(
#     "-c",
#     "--slideshow-progress",
#     dest="slideshow_progress",
#     default=False,
#     help="countdown for of total slides in slideshow are shown",
#     action="store_true",
# )


# parser.add_argument(
#     "-ow",
#     "--overlay-width",
#     type=create_restricted_float(0, 1),
#     dest="overlay_width",
#     default=0.05,
#     help="width of overlay with info relative to pain window from 0.0 to 1.0",
# )

# parser.add_argument(
#     "-oo",
#     "--overlay-opacity",
#     type=create_restricted_float(0, 1),
#     dest="overlay_opacity",
#     default=0.3,
#     help="opacity of overlay info from 0.0 to 1.0",
# )

# parser.add_argument(
#     "-s", "--source", type=str, dest="source", help="folder with images"
# )

# parser.add_argument(
#     "-se",
#     "--slide-extensions",
#     type=str,
#     nargs="*",
#     dest="slide_extensions",
#     default=default_extensions,
#     help=f"images extensions to use for slideshow default value: {' '.join(default_extensions)}",
# )


# parser.add_argument(
#     "--order",
#     dest="order",
#     default="random",
#     choices=[i.value for i in OrderStrategy],
#     type=OrderStrategy,
#     help=("order," " random - random order"),
# )


__all__ = ["parse_args", "parser", "ArgNamespace"]
