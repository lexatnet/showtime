from app.slides.slide_receptor import SlideReceptor
from app.slides.slide import Slide


class UISlideReceptor(SlideReceptor):
    def __init__(self, ui):
        super().__init__()
        self._ui = ui

    def recept_slide(self, slide: Slide):
        self._ui.display_slide(slide.path)
