"""API компонента slides_stream: исполнение hook-скриптов конфигурации."""

import random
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
    """API slides_stream.

    Разбирает параметры хуков ``on_recept_beat`` и
    ``on_after_metadata_loaded`` из конфигурации и исполняет их
    скрипты в контексте компонента.
    """

    def __init__(self, component: C, logger: L, params) -> None:
        """Разобрать параметры хуков из ``params``."""
        super().__init__(component=component, logger=logger, params=params)

        self.on_after_metadata_loaded_script: Script | None = None
        self.on_recept_beat_script: Script | None = None

        if params.get("on_recept_beat"):
            self.on_recept_beat_script = Script(params["on_recept_beat"])
        if params.get("on_after_metadata_loaded"):
            self.on_after_metadata_loaded_script = Script(
                params["on_after_metadata_loaded"]
            )

        # Статическая часть контекста: замыкания зависят только от
        # self/component и не меняются между битами. Горячий путь —
        # on_recept_beat на каждый бит; строим словарь один раз, per-call
        # добавляется только ``load_from_context`` (зависит от hook_context).
        self._static_context: dict[str, Any] = self._build_static_context()

    def _build_static_context(self) -> dict[str, Any]:
        """Собрать постоянные callable-хелперы контекста hook-скрипта."""

        def set_slides(slides: list[Slide]):
            """Заменить список слайдов компонента."""
            self.component.slides = slides

        def get_slide_metadata(slide: Slide) -> Metadata | None:
            """Метаданные слайда или None, если их нет."""
            meta: list[Metadata] = self.component.metadata_cache.get(ids=[slide.path])
            if meta:
                return meta[0]
            return None

        def get_slide_rate(slide: Slide) -> int | None:
            """Рейтинг слайда из метаданных или None."""
            meta = get_slide_metadata(slide)
            if meta:
                return meta.rate
            return None

        def get_slide_tags(slide: Slide) -> list[str] | None:
            """Теги слайда из метаданных или None."""
            meta: Metadata | None = get_slide_metadata(slide)
            if meta:
                return meta.tags
            return None

        return {
            "get_slides": lambda: self.component.slides,
            "set_slides": set_slides,
            "get_slide_metadata": get_slide_metadata,
            "get_slide_rate": get_slide_rate,
            "get_slide_tags": get_slide_tags,
            "shuffling": lambda sequence: random.sample(sequence, k=len(sequence)),
            "set_next_slide": self.component.set_next_slide,
            "emit_current_slide": self.component.emit_current_slide,
            "log": lambda data: self.logger.info(pformat(data)),
        }

    def _get_script_context(self, hook_context: Context) -> dict[str, Any]:
        """Собрать контекст исполнения hook-скрипта.

        Args:
            hook_context: контекст хука (например, данные бита).

        Returns:
            Словарь callable-хелперов, доступных скрипту.
        """
        return {"load_from_context": hook_context.get, **self._static_context}

    def on_recept_beat(self, beat: Beat) -> None:
        """Исполнить скрипт хука приёма бита, если он задан."""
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
        """Исполнить скрипт хука после загрузки метаданных, если он задан."""
        if self.on_after_metadata_loaded_script:
            self.on_after_metadata_loaded_script.exec(
                context=self._get_script_context(hook_context=Context())
            )


__all__ = ["BaseSlidesStreamAPI"]
