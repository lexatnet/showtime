import argparse
from collections import namedtuple


from .log import LoggingLevel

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
    help="path to configuration file",
)


parser.add_argument(
    "-m",
    "--metadata",
    type=str,
    dest="metadata",
    help="path to json file to store/load slides metadata",
)

parser.add_argument(
    "--log",
    dest="logging_level",
    default="error",
    choices=[i.value for i in LoggingLevel],
    type=LoggingLevel,
    help=(
        "logging level,"
        " error - logging errors only,"
        " info - logging general information"
        " debug - logging detailed information for debug application"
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
