import random
from functools import wraps
from pprint import pformat
from typing import Any, TypeVar

from app.lib.component.base import BaseComponentAPI, BaseComponentLoggerAdapter
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.expressions import Context, ContextValue, Script

from .types.component import BaseSlidesStreamComponentProto

C = TypeVar("C")
L = TypeVar("L")


class BaseSlidesStreamAPI[
    C: BaseSlidesStreamComponentProto, L: BaseComponentLoggerAdapter
](BaseComponentAPI[C, L]):
    def __init__(self, component: C, logger: L, params) -> None:
        super().__init__(component=component, logger=logger, params=params)
        # self._on_recept_beat_expression_script = None

        self.on_after_metadata_loaded_script: Script | None = None
        self.on_recept_beat_script: Script | None = None

        if params.get("on_recept_beat"):
            self.on_recept_beat_script = Script(params["on_recept_beat"])
        if params.get("on_after_metadata_loaded"):
            self.on_after_metadata_loaded_script = Script(
                params["on_after_metadata_loaded"]
            )

    def _get_script_context(self, hook_context: Context) -> dict[str, Any]:

        def set_slides(slides: list[Slide]):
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
            meta: Metadata | None = get_slide_metadata(slide)
            if meta:
                return meta.tags
            return None

        return {
            "load_from_context": lambda name: hook_context.get(name),
            "get_slides": lambda: self.component.slides,
            "set_slides": lambda slides: set_slides(slides=slides),
            "get_slide_metadata": lambda slide: get_slide_metadata(slide=slide),
            "get_slide_rate": lambda slide: get_slide_rate(slide=slide),
            "get_slide_tags": lambda slide: get_slide_tags(slide=slide),
            "shuffling": lambda sequence: random.sample(sequence, k=len(sequence)),
            "set_next_slide": lambda: self.component.set_next_slide(),
            "emit_current_slide": lambda: self.component.emit_current_slide(),
            "log": lambda data: self.logger.info(pformat(data)),
        }

    def on_recept_beat(self, beat: Beat) -> None:
        if self.on_recept_beat_script:
            context = Context()
            context.add("beat.pattern_id", beat.pattern_id)
            context.add("beat.pattern_name", beat.pattern_name)
            context.add("beat.pattern_part", ContextValue(float, beat.pattern_part))
            context.add("beat.pattern_accent", ContextValue(float, beat.pattern_accent))

            self.on_recept_beat_script.exec(
                context=self._get_script_context(hook_context=context)
            )

    def on_after_metadata_loaded(self) -> None:
        if self.on_after_metadata_loaded_script:
            self.on_after_metadata_loaded_script.exec(
                context=self._get_script_context(hook_context=Context())
            )


__all__ = ["BaseSlidesStreamAPI"]
