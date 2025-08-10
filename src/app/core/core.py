import logging
from contextlib import contextmanager

from app.components.componens import Components
from app.components.linker import Linker
from app.config import Config
from app.core.signal_bus import SignalBus
from app.core.status import Status
from app.core.timeline_progress_meter import TimelineProgressMeter
from app.core.ui_slide_receptor import UISlideReceptor
from app.lib.expressions import Context
from app.ui import MainWindow


logger = logging.getLogger(__name__)


class Core:
    def __init__(self, config: Config):
        self._config = config
        self._slide_streams = None
        self._main_window = None
        self._timeline = None
        self._tick_stream = None
        self._filter = None
        self._context = None
        self._status = Status.IDLE
        self._signal_bus = None
        self._timeline_progress_meter = None
        self._tick_bus = None
        self._tap_receptor = None
        self._slides_sources = None
        self._slides_sources_router = None
        self._beats_streams = None
        self._beat_router = None
        self._slide_router = None
        self._selected_beat_stream = None
        self._selected_slide_stream = None
        self._components = None
        self._linker = None

    @property
    def components(self):
        if self._components is None:
            self._components = Components(config=self._config.components)
        return self._components

    @property
    def linker(self):
        if self._linker is None:
            self._linker = Linker(
                components=self.components, connections=self._config.connections
            )
        return self._linker

    @property
    def context(self):
        if self._context is None:
            self._context = Context()
            # self._context.add("bpm", ContextValue(float, self.bpm))
        return self._context

    # @property
    # def filter(self):
    #     if self._filter is None:
    #         self._filter = BeatFilter(
    #             beat_receptor=self.slide_stream,
    #             predicate=self._config.filter.expression,
    #             context=self.context,
    #         )
    #     return self._filter

    # @property
    # def slides_sources(self) -> dict[SlidesSourceName, SlidesSourceBase]:
    #     if self._slides_sources is None:
    #         slides_source_type_map = {SlidesSourceType.FOLDER: SlidesSourceFolder}
    #         slides_sources = {}
    #         for slides_source_config in self._config.slides_sources.values():
    #             slides_sources[slides_source_config.name] = slides_source_type_map[
    #                 slides_source_config.type
    #             ](name=slides_source_config.name, params=slides_source_config.params)

    #         self._slides_sources = slides_sources
    #     return self._slides_sources

    # @property
    # def selected_beat_stream(self) -> BeatsStream:
    #     if self._selected_beat_stream is None:
    #         if len(self.beats_streams) > 0:
    #             self._selected_beat_stream = list(self.beats_streams.values())[0]
    #     return self._selected_beat_stream

    # @property
    # def beats_streams(self) -> dict[BeatsStreamName, BeatsStream]:
    #     if self._beats_streams is None:
    #         beat_stream_type_map = {BeatsStreamType.TIMELINE: TimelineBeatStream}
    #         beat_streams = {}
    #         for beat_stream_config in self._config.beat_streams.values():
    #             beat_streams[beat_stream_config.name] = beat_stream_type_map[
    #                 beat_stream_config.type
    #             ](
    #                 name=beat_stream_config.name,
    #                 receptor=self.beats_streams_router.get_receptor(
    #                     beat_stream_config.name
    #                 ),
    #                 params=beat_stream_config.params,
    #             )

    #         self._beats_streams = beat_streams
    #     return self._beats_streams

    # @property
    # def beats_streams_router(self):
    #     if self._beat_router is None:
    #         self._beat_router = BeatsStreamsRouter(
    #             routes=self._config.beats_streams_routes,
    #             slides_streams=self.slide_streams,
    #         )
    #     return self._beat_router

    # @property
    # def slides_sources_router(self):
    #     if self._slides_sources_router is None:
    #         self._slides_sources_router = SlidesSourcesRouter(
    #             slides_sources=self.slides_sources,
    #             routes=self._config.slides_sources_routes,
    #         )
    #     return self._slides_sources_router

    # @property
    # def slides_streams_router(self):
    #     if self._slide_router is None:
    #         self._slide_router = SlideStreamsRouter(
    #             config=self._config,
    #             slide_receptor=UISlideReceptor(self.main_window),
    #         )
    #     return self._slide_router

    # @property
    # def slide_streams(self) -> dict[SlidesStreamName, SlideStream]:
    #     if self._slide_streams is None:
    #         slide_stream_type_map = {
    #             SlidesStreamType.GENERAL: SlideStream,
    #             SlidesStreamType.RANDOM: RandomSlideStream,
    #         }
    #         slide_streams = {}
    #         for slide_stream_config in self._config.slide_streams.values():
    #             slide_streams[slide_stream_config.name] = slide_stream_type_map[
    #                 slide_stream_config.type
    #             ](
    #                 name=slide_stream_config.name,
    #                 receptor=self.slides_streams_router,
    #                 slides_source=self.slides_sources_router.get_loader(
    #                     slide_stream_config.name
    #                 ),
    #                 params=slide_stream_config.params,
    #             )

    #         self._slide_streams = slide_streams

    #     return self._slide_streams

    # @property
    # def selected_slide_stream(self) -> BeatsStream:
    #     if self._selected_slide_stream is None:
    #         if len(self.slide_streams) > 0:
    #             self._selected_slide_stream = list(self.slide_streams.values())[0]
    #     return self._selected_slide_stream

    # @property
    # def timeline_progress_meter(self):
    #     if self._timeline_progress_meter is None:
    #         self._timeline_progress_meter = TimelineProgressMeter(
    #             timeline=self.selected_beat_stream.timeline, signal_bus=self.signal_bus
    #         )
    #     return self._timeline_progress_meter

    # @property
    # def tick_bus(self):
    #     if self._tick_bus is None:
    #         receptors = [
    #             beat_stream.tick_receptor for beat_stream in self.beats_streams.values()
    #         ]
    #         receptors.append(self.timeline_progress_meter)
    #         self._tick_bus = TickBus(receptors=receptors)
    #     return self._tick_bus

    # @property
    # def tick_stream(self):
    #     if self._tick_stream is None:
    #         self._tick_stream = QTickStream(
    #             receptor=self.tick_bus, tick_interval=self._config.tick_delta
    #         )
    #     return self._tick_stream

    def run(self):
        self.status = Status.IN_PROGRESS
        self.linker.linking()

    # @property
    # def signal_bus(self):
    #     if self._signal_bus is None:
    #         self._signal_bus = SignalBus()
    #     return self._signal_bus

    # @property
    # def main_window(self):
    #     if self._main_window is None:
    #         self._main_window = MainWindow(status=self.status)
    #         self._main_window.signal_exit.connect(self.exit)
    #         self._main_window.signal_toggle_pause.connect(self.toggle_pause)
    #         self._main_window.signal_display_next_slide.connect(self.display_next_slide)
    #         self._main_window.signal_display_previous_slide.connect(
    #             self.display_previous_slide
    #         )
    #         self._main_window.signal_tap.connect(self.tap_tempo)
    #         self._main_window.signal_reset_tap.connect(self.reset_tap_tempo)
    #         self.signal_bus.signal_status_changed.connect(
    #             self._main_window.update_status
    #         )
    #         self.signal_bus.signal_beat_progress.connect(
    #             self._main_window.beat_progress_updated
    #         )
    #         self.signal_bus.signal_pattern_progress.connect(
    #             self._main_window.pattern_progress_updated
    #         )
    #         self.signal_bus.signal_bpm_changed.connect(self._main_window.bpm_updated)

    #     return self._main_window

    # def exit(self):
    #     self.tick_stream.stop()
    #     logger.info("exit")

    # @property
    # def status(self):
    #     return self._status

    # @status.setter
    # def status(self, value: Status):
    #     if self._status != value:
    #         self._status = value
    #         logger.info("status changed to (%s)", self._status)
    #         self.signal_bus.signal_status_changed.emit(self._status)

    # def toggle_pause(self):
    #     logger.info("toggle pause current status(%s)", self._status)
    #     if self.is_in_progress:
    #         self.tick_stream.hold()
    #         self.status = Status.PAUSED
    #     elif self.is_paused:
    #         self.tick_stream.release()
    #         self.status = Status.IN_PROGRESS

    # @property
    # def is_paused(self):
    #     return self.status == Status.PAUSED

    # @property
    # def is_in_progress(self):
    #     return self.status == Status.IN_PROGRESS

    # def display_next_slide(self):
    #     logger.info("display next slide")
    #     if isinstance(self.selected_beat_stream, TimelineBeatStream):
    #         self.selected_beat_stream.timeline.reset_beat_progress()
    #         self.selected_beat_stream.timeline.reset_pattern_progress()
    #     self.selected_slide_stream.send_next_slide()

    # def display_previous_slide(self):
    #     logger.info("display previous slide")
    #     self.selected_slide_stream.send_previous_slide()

    # @property
    # def tap_receptor(self):
    #     if self._tap_receptor is None:
    #         self._tap_receptor = TapReceptor()
    #     return self._tap_receptor

    # def tap_tempo(self):
    #     self.tap_receptor.recept_tap()
    #     if self.tap_receptor.bpm is not None:
    #         self.set_bpm(self.tap_receptor.bpm)

    # def reset_tap_tempo(self):
    #     self.tap_receptor.clear_taps()

    # def set_bpm(self, value: float):
    #     if isinstance(self.selected_beat_stream, TimelineBeatStream):
    #         self.selected_beat_stream.bpm.value = value
    #         self.selected_beat_stream.timeline.reset_beat_progress()
    #         self.selected_beat_stream.timeline.reset_pattern_progress()
    #     self.signal_bus.signal_bpm_changed.emit(value)

    # @contextmanager
    # def pause_on(self):
    #     was_paused = False

    #     if not self.is_paused:
    #         was_paused = True
    #         self.toggle_pause()
    #     try:
    #         yield was_paused
    #     finally:
    #         if was_paused:
    #             self.toggle_pause()

    def __del__(self):
        logger.info("instance deleted")


__all__ = [
    "Core",
]
