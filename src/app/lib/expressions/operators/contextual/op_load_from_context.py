from ..contextual_operator import ContextualOperator
from ...context import Context


class OP_load_from_context(ContextualOperator):
    def eval(self, arguments, context: Context):
        return context.get(key=arguments[0])
