from app.core.config.config import Config
from app.core.ui_slide_receptor import UISlideReceptor
from app.slides.slide import Slide
from app.slides.slide_receptor import SlideReceptor


class SlideStreamsRouter(SlideReceptor):
    def __init__(self, config: Config, slide_receptor: UISlideReceptor):
        self._config = config
        self._slide_receptor = slide_receptor

    def recept_slide(self, slide: Slide):
        self._slide_receptor.recept_slide(slide)
