from app.core.config.config import (
    SlidesStreamName,
    SlidesSourceName,
    SlidesSourcesRoute,
)
from app.slides.slide import Slide
from app.slides.sources.base import SlidesSourceBase
import itertools


class SlidesSourcesRouterLoader(SlidesSourceBase):
    def __init__(self, slides_sources: dict[SlidesSourceName, SlidesSourceBase]):
        self._slides_sources = slides_sources

    def load(self) -> list[Slide]:
        return list(
            itertools.chain.from_iterable(
                [
                    slides_source.load()
                    for slides_source in self._slides_sources.values()
                ]
            )
        )


class SlidesSourcesRouter:
    def __init__(
        self,
        slides_sources: dict[SlidesSourceName, SlidesSourceBase],
        routes: list[SlidesSourcesRoute],
    ):
        self._slides_sources = slides_sources
        self._routes = routes

    def get_loader(
        self, slide_stream_name: SlidesStreamName
    ) -> SlidesSourcesRouterLoader:
        routed_slides_sources = set(
            list(
                itertools.chain.from_iterable(
                    [
                        route.sources
                        for route in self._routes
                        if slide_stream_name in route.targets
                    ]
                )
            )
        )
        return SlidesSourcesRouterLoader(
            slides_sources={
                slides_source_name: self._slides_sources[slides_source_name]
                for slides_source_name in routed_slides_sources
            }
        )
