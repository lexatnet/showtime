import logging
from functools import wraps

from app.beat.beat import Beat
from app.beat.beats_receptor import BeatsReceptor
from app.core.config.config import SlidesStreamName, SlideStreamParams
from app.slides.sources.base import SlidesSourceBase

from app.lib.expressions import Context, ContextValue, Expression, Script

from .slide_receptor import SlideReceptor

logger = logging.getLogger(__name__)


class SlidesStreamAPI:
    def __init__(self, params) -> None:
        logging.warning(
            "Params %s",
            params,
        )
        self._params = params
        self._on_recept_beat_expression_script = None

    @property
    def on_recept_beat_script(self):
        if self._on_recept_beat_expression_script is None:
            self._on_recept_beat_expression_script = Script(
                self._params["on_recept_beat"]
            )
        return self._on_recept_beat_expression_script

    def get_beat_context(self, beat: Beat):
        context = Context()
        context.add("beat.pattern_id", beat.pattern_id)
        context.add("beat.pattern_name", beat.pattern_name)
        context.add("beat.pattern_part", ContextValue(float, beat.pattern_part))
        context.add("beat.pattern_accent", ContextValue(float, beat.pattern_accent))
        return context

    @staticmethod
    def on_recept_beat(func):
        @wraps(func)
        def decorated(slides_stream, beat: Beat):
            self: SlidesStreamAPI = slides_stream.slides_stream_api
            context = self.get_beat_context(beat=beat)
            next_slide = False

            def _next():
                nonlocal next_slide
                next_slide = True

            expression_context = {
                "load_from_context": lambda name: context.get(name),
                "next": _next,
            }
            self.on_recept_beat_script.exec(context=expression_context)
            if not next_slide:
                return
            return func(slides_stream, beat=beat)

        return decorated


class SlideStream(BeatsReceptor):
    def __init__(
        self,
        name: SlidesStreamName,
        receptor: SlideReceptor,
        slides_source: SlidesSourceBase,
        params: SlideStreamParams,
    ) -> None:
        self._name = name
        self._current_slide_index = 0
        self._slide_receptor = receptor
        self._slides_source = slides_source
        self._params = params
        self._slides = self._slides_source.load()
        self.slides_stream_api = SlidesStreamAPI(params=params.hooks)

    @SlidesStreamAPI.on_recept_beat
    def recept_beat(self, beat: Beat):
        self._set_next_slide()
        self._slide_receptor.recept_slide(self.current_slide)

    @property
    def name(self):
        return self._name

    @property
    def current_slide(self):
        return self._slides[self._current_slide_index]

    @property
    def next_slide_index(self):
        return (self._current_slide_index + 1) % len(self._slides)

    @property
    def previous_slide_index(self):
        return (len(self._slides) + self._current_slide_index - 1) % len(self._slides)

    def _set_next_slide(self):
        self._current_slide_index = self.next_slide_index

    def _set_previous_slide(self):
        self._current_slide_index = self.previous_slide_index

    def send_previous_slide(self):
        self._set_previous_slide()
        self._slide_receptor.recept_slide(self.current_slide)

    def send_next_slide(self):
        self._set_next_slide()
        self._slide_receptor.recept_slide(self.current_slide)
