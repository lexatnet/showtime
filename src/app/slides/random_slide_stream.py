from app.slides.slide_stream import SlideStream
from .slide import Slide
from .slide_receptor import SlideReceptor
import random


class RandomSlideStream(SlideStream):
    def __init__(self, slide_receptor: SlideReceptor, slides: list[Slide]):
        randomized_slides = random.sample(slides, k=len(slides))
        super().__init__(slide_receptor=slide_receptor, slides=randomized_slides)

