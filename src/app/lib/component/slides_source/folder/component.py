import logging

from app.lib.channel.slides_source import (
    SlidesData,
    SlidesSourceState,
    SlidesSourceStateData,
)
from app.lib.component.slides_source.base import BaseSlidesSourceComponent
from app.lib.dto.component.slides_source.folder.config import (
    FolderSlidesSourceComponentConfig,
)
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.util.async_task import AsyncTask, default_pool

from .get_files import get_files

logger = logging.getLogger(__name__)


class FolderSlidesSourceComponent(
    BaseSlidesSourceComponent[FolderSlidesSourceComponentConfig]
):
    """Источник слайдов из папки; обход каталога — вне UI-потока.

    Запрос get_slides отвечает сразу состоянием LOADING, список слайдов
    приходит отдельным сигналом по завершении worker'а. Повторный запрос
    во время загрузки инкрементирует generation: результат устаревшего
    прогона отбрасывается.
    """

    def __init__(self, /, parent=..., *, component_config=..., app_config=...) -> None:
        super().__init__(
            parent=parent, component_config=component_config, app_config=app_config
        )
        self._load_generation = 0

    def on_signal_slides_source_get_state(self) -> None:
        self.send(
            self.slides_source_channel,
            self.slides_source_channel.signal_state,
            SlidesSourceStateData(state=SlidesSourceState.READY),
        )

    def on_signal_slides_source_get_slides(self) -> None:
        self._load_generation += 1
        generation = self._load_generation
        self.send(
            self.slides_source_channel,
            self.slides_source_channel.signal_state,
            SlidesSourceStateData(state=SlidesSourceState.LOADING),
        )
        AsyncTask(self._load).on_finished(
            lambda slides: self._send_slides(slides=slides, generation=generation)
        ).on_failed(self._log_load_failure).run(pool=default_pool())

    def _load(self) -> list[Slide]:
        """Обход папки в потоке пула (выполняется по запросу get_slides)."""
        slides_files = get_files(
            path=self.component_config.path,
            extensions_filter=self.component_config.slides_extensions,
        )
        return [Slide(path=path) for path in slides_files]

    def _send_slides(self, /, *, slides: list[Slide], generation: int) -> None:
        if generation != self._load_generation:
            # пока грузились, пришёл новый запрос — результат устарел
            logger.info("Slides load dropped: superseded (generation %d)", generation)
            return
        self.send(
            self.slides_source_channel,
            self.slides_source_channel.signal_state,
            SlidesSourceStateData(state=SlidesSourceState.READY),
        )
        self.send(
            self.slides_source_channel,
            self.slides_source_channel.signal_slides,
            SlidesData(slides=slides),
        )

    def _log_load_failure(self, error: Exception) -> None:
        logger.error("Slides load failed: %s", error)

    def load(self) -> list[Slide]:
        # синхронный вариант для тестов/прямого вызова
        slides_files = get_files(
            path=self.component_config.path,
            extensions_filter=self.component_config.slides_extensions,
        )
        return [Slide(path=path) for path in slides_files]


__all__ = ["FolderSlidesSourceComponent"]
