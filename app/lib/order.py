from abc import ABC, abstractmethod
import random

from enum import StrEnum


class OrderStrategy(StrEnum):
    RANDOM = "random"


class BaseOrderStrategy(ABC):

    @abstractmethod
    def order_slides(self, slides):
        pass


class RandomOrderStrategy(BaseOrderStrategy):
    def __init__(self):
        super().__init__()

    def order_slides(self, slides):
        return random.sample(slides, k=len(slides))


order_strategies = {OrderStrategy.RANDOM: RandomOrderStrategy}


class Order:
    def __init__(self, strategy: OrderStrategy):
        super().__init__()
        self.strategy = order_strategies[strategy]()

    def order_slides(self, slides):
        return self.strategy.order_slides(slides=slides)
