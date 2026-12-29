"""API компонента slides_stream: исполнение hook-скриптов конфигурации."""

import random
from pprint import pformat
from typing import Any, TypeVar

from app.lib.component.base import BaseComponentAPI, BaseComponentLoggerAdapter
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.expressions import Context, ContextValue, Script, script_from_config

from .history import SHOW_HISTORY_LIMIT
from .types.component import BaseSlidesStreamComponentProto

C = TypeVar("C")
L = TypeVar("L")


class BaseSlidesStreamAPI[
    C: BaseSlidesStreamComponentProto, L: BaseComponentLoggerAdapter
](BaseComponentAPI[C, L]):
    """API slides_stream.

    Разбирает параметры хуков ``on_recept_beat``,
    ``on_after_metadata_loaded`` и ``on_prediction`` из конфигурации и
    исполняет их скрипты в контексте компонента.
    """

    def __init__(self, component: C, logger: L, params) -> None:
        """Разобрать параметры хуков из ``params``."""
        super().__init__(component=component, logger=logger, params=params)

        # политика исполнения кода: без согласия
        # файловые хуки не загружаются, --no-scripts отключает все
        component_config = getattr(component, "component_config", None)
        policy = component_config.code if component_config is not None else None
        self.on_after_metadata_loaded_script: Script | None = script_from_config(
            params.get("on_after_metadata_loaded"), policy
        )
        self.on_recept_beat_script: Script | None = script_from_config(
            params.get("on_recept_beat"), policy
        )
        self.on_prediction_script: Script | None = script_from_config(
            params.get("on_prediction"), policy
        )

        # Статическая часть контекста: замыкания зависят только от
        # self/component и не меняются между битами. Горячий путь —
        # on_recept_beat на каждый бит; строим словарь один раз, per-call
        # добавляется только ``load_from_context`` (зависит от hook_context).
        self._prediction_collector = _PredictionCollector()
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

        def fact(name: str) -> int | None:
            """Значение read-only факта компонента или None для неизвестного."""
            if not isinstance(name, str):
                return None
            if name == "shown_total":
                return self.component.history.shown_total
            if name == "history_length":
                return self.component.history.history_length
            if name == "library_index":
                return self.component.playlist.current_index
            if name == "library_count":
                return len(self.component.playlist)
            return None

        def recent_shows(limit: int = SHOW_HISTORY_LIMIT) -> list[dict[str, Any]]:
            """Последние показы (старые → новые) копиями словарей."""
            if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
                return []
            return [record.as_dict() for record in self.component.history.recent(limit)]

        def current_index() -> int:
            """Индекс текущего слайда в библиотеке."""
            return self.component.playlist.current_index

        def slides_by_tag(tag: str) -> list[Slide]:
            """Слайды библиотеки с тегом ``tag`` (порядок библиотеки, копия)."""
            return self.component.metadata_index.slides_by_tag(tag)

        def slides_by_rate(rate: int) -> list[Slide]:
            """Слайды библиотеки с рейтингом ровно ``rate`` (0 — без оценки)."""
            return self.component.metadata_index.slides_by_rate(rate)

        def all_tags() -> list[str]:
            """Все теги библиотеки по алфавиту (копия)."""
            return self.component.metadata_index.all_tags()

        def refresh_metadata() -> bool:
            """Перезапросить метаданные библиотеки (после правки тегов/оценки)."""
            return self.component.refresh_metadata()

        def set_current_slide(index: int) -> None:
            """Сделать текущим слайд с индексом в библиотеке (тихо игнорирует плохой)."""
            if isinstance(index, bool) or not isinstance(index, int):
                return
            self.component.set_current_slide(index)

        return {
            "get_slides": lambda: self.component.slides,
            "set_slides": set_slides,
            "get_slide_metadata": get_slide_metadata,
            "get_slide_rate": get_slide_rate,
            "get_slide_tags": get_slide_tags,
            "fact": fact,
            "recent_shows": recent_shows,
            "current_index": current_index,
            "slides_by_tag": slides_by_tag,
            "slides_by_rate": slides_by_rate,
            "all_tags": all_tags,
            "refresh_metadata": refresh_metadata,
            "set_current_slide": set_current_slide,
            "shuffling": lambda sequence: random.sample(sequence, k=len(sequence)),
            "set_next_slide": self.component.set_next_slide,
            "emit_current_slide": self.component.emit_current_slide,
            "log": lambda data: self.logger.info(pformat(data)),
            # предсказание: скрипт передаёт кандидатов (по вероятности)
            "predict": self._prediction_collector.add,
        }

    def on_prediction(self, beat: Beat | None) -> list[Slide]:
        """Кандидаты следующего слайда: хук on_prediction либо дефолт.

        Дефолт (хук не задан) — следующий слайд плейлиста за текущим.
        Скрипт хука получает контекст данных бита ``beat`` (None — до
        первого бита: скрипт исполняется с пустым hook-контекстом) и
        передаёт кандидатов через хелпер ``predict(slides)`` — порядок
        в списке = порядок вероятности.

        В контексте есть ``beat.next_ns`` — срок следующей точки сетки в
        монотонных нс (lookahead): предсказание относится к показу через
        бит, и подготовить переход за 0 мс нельзя. Значение отсутствует,
        если источник будущее не знает (распознанный бит, off/tempo).

        Returns:
            Кандидаты (может быть пустым — тогда UI просто не греет кеш).
        """
        self._prediction_collector.reset()
        if self.on_prediction_script:
            context = Context()
            if beat is not None:
                context.add("beat.pattern_id", beat.pattern_id)
                context.add("beat.pattern_name", beat.pattern_name)
                context.add("beat.pattern_part", ContextValue(float, beat.pattern_part))
                context.add(
                    "beat.pattern_accent",
                    ContextValue(float, beat.pattern_accent),
                )
                context.add("beat.origin", str(beat.origin))
                context.add("beat.source", beat.source)
                # lookahead: срок следующей точки сетки — под него готовим и
                # переход, поэтому скрипт решает слайд для N+1, а не для
                # текущего бита
                if beat.next_ns is not None:
                    context.add("beat.next_ns", int(beat.next_ns))
                # будущий бит известен (таймлайн): точные данные N+1
                preview = beat.preview
                if preview is not None:
                    context.add("beat.next_pattern_id", preview.pattern_id)
                    context.add("beat.next_pattern_name", preview.pattern_name)
                    context.add(
                        "beat.next_pattern_part",
                        ContextValue(float, preview.pattern_part),
                    )
                    context.add(
                        "beat.next_pattern_accent",
                        ContextValue(float, preview.pattern_accent),
                    )
                    context.add("beat.next_origin", str(preview.origin))
                    context.add("beat.next_source", preview.source)
            self.on_prediction_script.exec(
                context=self._get_script_context(hook_context=context)
            )
            candidates = self._prediction_collector.candidates
            if candidates:
                return candidates
        # дефолт: сосед текущего слайда в плейлисте
        playlist = self.component.playlist
        if len(playlist) < 2:
            return []
        next_index = (playlist.current_index + 1) % len(playlist)
        return [playlist.slides[next_index]]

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
            # идентичность и вид бита: по ним скрипт решает, его ли это бит
            # (при нескольких источниках имя — единственный признак)
            context.add("beat.origin", str(beat.origin))
            context.add("beat.source", beat.source)

            self.on_recept_beat_script.exec(
                context=self._get_script_context(hook_context=context)
            )

    def on_after_metadata_loaded(self) -> None:
        """Исполнить скрипт хука после загрузки метаданных, если он задан."""
        if self.on_after_metadata_loaded_script:
            self.on_after_metadata_loaded_script.exec(
                context=self._get_script_context(hook_context=Context())
            )


class _PredictionCollector:
    """Копит кандидатов, переданных хуком on_prediction через predict().

    Слайды дедуплицируются по пути, порядок первого добавления
    сохраняется (порядок вероятности).
    """

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Начать новый сбор (перед исполнением хука)."""
        self._candidates: list[Slide] = []
        self._seen: set[str] = set()

    def add(self, slides: list[Slide]) -> None:
        """Добавить кандидатов (вызывается из хук-скрипта как predict(slides))."""
        for slide in slides:
            if slide.path not in self._seen:
                self._seen.add(slide.path)
                self._candidates.append(slide)

    @property
    def candidates(self) -> list[Slide]:
        """Собранные кандидаты в порядке добавления."""
        return list(self._candidates)


__all__ = ["BaseSlidesStreamAPI"]
