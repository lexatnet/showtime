from abc import ABC, abstractmethod
from ..context import Context


class BaseOperator(ABC):
    def __init__(self, name: str) -> None:
        pass

    @abstractmethod
    def eval(self, arguments):
        pass
