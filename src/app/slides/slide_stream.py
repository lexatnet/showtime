from app.beat.beat import Beat
from app.beat.beat_receptor import BeatReceptor
from .slide import Slide
from .slide_receptor import SlideReceptor


class SlideStream(BeatReceptor):
    def __init__(self, slide_receptor: SlideReceptor, slides: list[Slide]):
        self._current_slide_index = 0
        self._slide_receptor = slide_receptor
        self._slides = slides

    def recept_beat(self, beat: Beat):
        self._set_next_slide()
        self._slide_receptor.recept_slide(self.current_slide)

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
