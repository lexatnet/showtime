import logging
import uuid
from contextlib import contextmanager

from app.beat.beat_per_minute import BeatPerMinute

from app.beat.pattern import Pattern

# from app.beat.tick_stream import TickStream
from app.beat.q_tick_stream import QTickStream
from app.beat.timeline import Timeline
from app.core.signal_bus import SignalBus
from app.core.status import Status
from app.core.ui_slide_receptor import UISlideReceptor
from app.filter.beat_filter import BeatFilter
from app.lib import get_files
from app.lib.expressions import Context, ContextValue
from app.slides.slide import Slide

from app.slides.slide_stream import SlideStream
from app.ui import MainWindow


logger = logging.getLogger(__name__)


def create_pattern(name: str, sructure: list[int]):
    return Pattern(
        id=str(uuid.uuid1()),
        name=name,
        depth=len(set(sructure)),
        length=len(sructure),
        structure=sructure,
    )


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
        self._status = Status.IDLE
        self._signal_bus = None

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
            self._tick_stream = QTickStream(
                receptor=self.timeline, tick_interval=self._config["tick_delta"]
            )
        return self._tick_stream

    def start(self):
        self.status = Status.IN_PROGRESS
        self.tick_stream.start()

    @property
    def signal_bus(self):
        if self._signal_bus is None:
            self._signal_bus = SignalBus()

        return self._signal_bus

    @property
    def main_window(self):
        if self._main_window is None:
            self._main_window = MainWindow(status=self.status)
            self._main_window.signal_exit.connect(self.exit)
            self._main_window.signal_toggle_pause.connect(self.toggle_pause)
            self._main_window.signal_display_next_slide.connect(self.display_next_slide)
            self._main_window.signal_display_previous_slide.connect(
                self.display_previous_slide
            )
            self.signal_bus.signal_status_changed.connect(
                self._main_window.update_status
            )

        return self._main_window

    def exit(self):
        self.tick_stream.stop()
        logger.info("exit")

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, value: Status):
        if self._status != value:
            self._status = value
            logger.info("status changed to (%s)", self._status)
            self.signal_bus.signal_status_changed.emit(self._status)

    def toggle_pause(self):
        logger.info("toggle pause current status(%s)", self._status)
        if self.is_in_progress:
            self.tick_stream.hold()
            self.status = Status.PAUSED
        elif self.is_paused:
            self.tick_stream.release()
            self.status = Status.IN_PROGRESS

    @property
    def is_paused(self):
        return self.status == Status.PAUSED

    @property
    def is_in_progress(self):
        return self.status == Status.IN_PROGRESS

    def display_next_slide(self):
        logger.info("display next slide")

    def display_previous_slide(self):
        logger.info("display previous slide")

    @contextmanager
    def pause_on(self):
        was_paused = False

        if not self.is_paused:
            was_paused = True
            self.toggle_pause()
        try:
            yield was_paused
        finally:
            if was_paused:
                self.toggle_pause()

    def __del__(self):
        logger.info("instance deleted")


__all__ = [
    "Core",
]
