from .operators.enums import Operator
from .operators.base_operator import BaseOperator
from .operators.contextual_operator import ContextualOperator


class Argument:
    def __init__(self, val) -> None:
        self.val = val

    def __repr__(self) -> str:
        return f"Argument({repr(self.val)})"

    def eval(self, context):
        if isinstance(self.val, Expression):
            return self.val.eval(context)
        return self.val


class Expression:
    def __init__(self, definition: dict) -> None:
        self.operator = Operator(definition["operator"]).handler
        self.arguments = [self.create_argument(arg) for arg in definition["arguments"]]

    def __repr__(self) -> str:
        return f"Expr(op={repr(self.operator)}, args={repr(self.arguments)})"

    @staticmethod
    def is_expression(val):
        return isinstance(val, dict)

    def create_argument(self, val):
        if self.is_expression(val):
            return Argument(Expression(val))
        return Argument(val)

    def eval(self, context):
        if isinstance(self.operator, ContextualOperator):
            return self.operator.eval(
                arguments=[argument.eval(context) for argument in self.arguments],
                context=context,
            )

        if isinstance(self.operator, BaseOperator):
            return self.operator.eval(
                arguments=[argument.eval(context) for argument in self.arguments]
            )

        return None
