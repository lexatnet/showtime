import itertools
from app.beat.beat import Beat
from app.beat.beats_receptor import BeatsReceptor
from app.core.config.config import BeatsStreamRoute, SlidesStreamName, BeatsStreamName
from app.slides.slide_stream import SlideStream


class BeatsStreamsRouterReceptor(BeatsReceptor):
    def __init__(
        self,
        slides_streams: dict[SlidesStreamName, SlideStream],
    ):
        self._slides_streams = slides_streams

    def recept_beat(self, beat: Beat):
        for slides_stream in self._slides_streams.values():
            slides_stream.recept_beat(beat=beat)


class BeatsStreamsRouter:
    def __init__(
        self,
        routes: list[BeatsStreamRoute],
        slides_streams: dict[SlidesStreamName, SlideStream],
    ):
        self._routes = routes
        self._slides_streams = slides_streams
        self._receptors = []

    def get_receptor(self, beats_stream_name: BeatsStreamName):
        targets_names = set(
            list(
                itertools.chain.from_iterable(
                    [
                        route.targets
                        for route in self._routes
                        if beats_stream_name in route.sources
                    ]
                )
            )
        )
        return BeatsStreamsRouterReceptor(
            slides_streams={
                slides_stream_name: self._slides_streams[slides_stream_name]
                for slides_stream_name in targets_names
            }
        )
