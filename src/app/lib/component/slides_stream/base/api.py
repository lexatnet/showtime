import random
from functools import wraps
from pprint import pformat
from typing import TypeVar

from app.lib.component.base import BaseComponentAPI, BaseComponentLoggerAdapter
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.expressions import Context, ContextValue, Script

from .types.component import BaseSlidesStreamComponentProto

C = TypeVar("C")
L = TypeVar("L")


class BaseSlidesStreamAPI[
    C: BaseSlidesStreamComponentProto, L: BaseComponentLoggerAdapter
](BaseComponentAPI[C, L]):
    def __init__(self, component, logger, params) -> None:
        super().__init__(component=component, logger=logger, params=params)
        # self._on_recept_beat_expression_script = None
        self._on_after_metadata_loaded_expression_script: Script | None = None

    # @property
    # def on_recept_beat_script(self):
    #     if self._on_recept_beat_expression_script is None:
    #         self._on_recept_beat_expression_script = Script(self._params["on_recept_beat"])
    #     return self._on_recept_beat_expression_script

    @property
    def on_after_metadata_loaded_script(self) -> Script | None:
        if (self._on_after_metadata_loaded_expression_script is None) and (
            self._params.get("on_after_metadata_loaded")
        ):
            self._on_after_metadata_loaded_expression_script = Script(
                self._params["on_after_metadata_loaded"]
            )
        return self._on_after_metadata_loaded_expression_script

    # def get_beat_context(self, beat: Beat):
    #     context = Context()
    #     context.add("beat.pattern_id", beat.pattern_id)
    #     context.add("beat.pattern_name", beat.pattern_name)
    #     context.add("beat.pattern_part", ContextValue(float, beat.pattern_part))
    #     context.add("beat.pattern_accent", ContextValue(float, beat.pattern_accent))
    #     return context

    # @staticmethod
    # def on_recept_beat(func):
    #     @wraps(func)
    #     def decorated(slides_stream, beat: Beat):
    #         self: BaseSlidesStreamAPI = slides_stream.slides_stream_api
    #         context = self.get_beat_context(beat=beat)
    #         next_slide = False

    #         def _next():
    #             nonlocal next_slide
    #             next_slide = True

    #         expression_context = {
    #             "load_from_context": lambda name: context.get(name),
    #             "get_slide_metadata": lambda name: context.get(name),
    #             "next": _next,
    #         }
    #         self.on_recept_beat_script.exec(context=expression_context)
    #         if not next_slide:
    #             return
    #         return func(slides_stream, beat=beat)

    #     return decorated

    def on_after_metadata_loaded(self) -> None:
        if self.on_after_metadata_loaded_script:
            context = Context()

            def set_slides(slides) -> list[Slide]:
                self.component.slides = slides

            def get_slide_metadata(slide: Slide) -> Metadata | None:
                meta: list[Metadata] = self.component.metadata_provider.get(
                    ids=[slide.path]
                )
                if meta:
                    return meta[0]
                return None

            def get_slide_rate(slide: Slide) -> int | None:
                meta = get_slide_metadata(slide)
                if meta:
                    return meta.rate
                return None

            def get_slide_tags(slide: Slide) -> list[str] | None:
                meta: Metadata = get_slide_metadata(slide)
                if meta:
                    return meta.tags
                return None

            expression_context = {
                "load_from_context": lambda name: context.get(name),
                "get_slides": lambda: self.component.slides,
                "set_slides": lambda slides: set_slides(slides=slides),
                "get_slide_metadata": lambda slide: get_slide_metadata(slide=slide),
                "get_slide_rate": lambda slide: get_slide_rate(slide=slide),
                "get_slide_tags": lambda slide: get_slide_tags(slide=slide),
                "shuffling": lambda sequence: random.sample(sequence, k=len(sequence)),
                "log": lambda data: self.logger.info(pformat(data)),
            }
            self.on_after_metadata_loaded_script.exec(context=expression_context)


__all__ = ["BaseSlidesStreamAPI"]
