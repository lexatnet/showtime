import os
import sys
import argparse
from collections import namedtuple
from .log import LoggingLevel


application_executable = sys.argv[0]
application_folder = os.path.dirname(application_executable)

default_config_path = os.path.join(application_folder, "showtime-config.json")

default_metadata_path = os.path.join(application_folder, "showtime-metadata.json")

default_logging_level = "error"


class SmartFormatter(argparse.HelpFormatter):
    def _split_lines(self, text, width):
        if text.startswith("R|"):
            return text[2:].splitlines()
        return argparse.HelpFormatter._split_lines(self, text, width)


ArgNamespace = namedtuple(
    "ArgNamespace",
    [
        "config_file_path",
        "metadata",
        "logging_level",
    ],
)

parser = argparse.ArgumentParser(
    prog="Showtime",
    description="shows images from folders",
    epilog="https://gitflic.ru/project/fract4lex/showtime",
    formatter_class=SmartFormatter,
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
    help=(f"R|(default value: {default_config_path})\n" "path to configuration file"),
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
    default=default_logging_level,
    choices=[i.value for i in LoggingLevel],
    type=LoggingLevel,
    help=(
        f"R|(default value: {default_logging_level})\n"
        "logging level:\n"
        " error - logging errors only,\n"
        " warning - logging errors and warnings only,\n"
        " info - logging general information\n"
        " debug - logging detailed information for debug application\n"
    ),
)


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
# def create_restricted_float(from_value: float, to_value: float):
#     def restricted_float(value):
#         try:
#             value = float(value)
#         except ValueError as error:
#             raise argparse.ArgumentTypeError(
#                 f"{value} not a floating-point literal"
#             ) from error

#         if value < from_value or value > to_value:
#             raise argparse.ArgumentTypeError(
#                 "{x} not in range [{from_value}, {to_value}]"
#             )
#         return value

#     return restricted_float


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
