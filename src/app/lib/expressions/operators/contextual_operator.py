from .base_operator import BaseOperator
from abc import abstractmethod
from ..context import Context


class ContextualOperator(BaseOperator):
    @abstractmethod
    def eval(self, arguments, context: Context):
        pass
