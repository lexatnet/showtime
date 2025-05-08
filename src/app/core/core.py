import uuid
from app.beat.beat import Beat
from app.beat.beat_per_minute import BeatPerMinute
from app.beat.beat_receptor import BeatReceptor
from app.beat.pattern import Pattern
from app.beat.tick_stream import TickStream
from app.beat.timeline import Timeline
from app.filter.beat_filter import BeatFilter
from app.lib import get_files
from app.lib.expressions import Context, ContextValue
from app.slides.slide import Slide
from app.slides.slide_receptor import SlideReceptor
from app.slides.slide_stream import SlideStream
from app.ui import MainWindow


def create_pattern(name: str, sructure: list[int]):
    return Pattern(
        id=str(uuid.uuid1()),
        name=name,
        depth=len(set(sructure)),
        length=len(sructure),
        structure=sructure,
    )


class ConsoleBeatReceptor(BeatReceptor):

    def print(self, val):
        # print(val, end="\r")
        print(val)

    def recept_beat(self, beat: Beat):
        self.print(f"Beat(pattern_part={beat.part}, pattern_accent={beat.accent})")


class UISlideReceptor(SlideReceptor):
    def __init__(self, ui):
        super().__init__()
        self._ui = ui

    def recept_slide(self, slide: Slide):
        self._ui.display_slide(slide.path)


class Core:
    def __init__(self, config):
        self._config = config
        self._slide_stream = None
        self._main_window = None
        self._timeline = None
        self._bpm = None
        self._tick_stream = None
        self._filter = None
        self._context = None

    @property
    def context(self):
        if self._context is None:
            self._context = Context()
            self._context.add("bpm", ContextValue(float, self.bpm))
        return self._context

    @property
    def filter(self):
        if self._filter is None:
            self._filter = BeatFilter(
                beat_receptor=self.slide_stream,
                predicate=self._config["filter"]["expression"],
                context=self.context,
            )
        return self._filter

    @property
    def slide_stream(self):
        if self._slide_stream is None:
            slides_files = get_files(
                path=self._config["source"],
                extensions_filter=self._config["default_extensions"],
            )
            slides = [Slide(path=path) for path in slides_files]
            self._slide_stream = SlideStream(
                slide_receptor=UISlideReceptor(self.main_window), slides=slides
            )
        return self._slide_stream

    @property
    def timeline(self):
        if self._timeline is None:
            flow = []

            for pattern_name in self._config["timeline"]["flow"]:
                flow.append(
                    create_pattern(pattern_name, self._config["patterns"][pattern_name])
                )

            self._timeline = Timeline(
                flow=flow, bpm=self.bpm, beat_receptor=self.filter
            )
        return self._timeline

    @property
    def bpm(self):
        if self._bpm is None:
            self._bpm = BeatPerMinute(
                value=self._config["bpm"], tick_delta=self._config["tick_delta"]
            )
        return self._bpm

    @property
    def tick_stream(self):
        if self._tick_stream is None:
            self._tick_stream = TickStream(
                receptor=self.timeline, tick_interval=self._config["tick_delta"]
            )
        return self._tick_stream

    def start(self):
        self.tick_stream.start()

    @property
    def main_window(self):
        if self._main_window is None:
            self._main_window = MainWindow()
        return self._main_window


__all__ = [
    "Core",
]
