from enum import StrEnum
from .boolean import OP_and, OP_or, OP_not, OP_eq, OP_greater_then
from .contextual.op_load_from_context import OP_load_from_context


class Operator(StrEnum):
    AND = "and"
    OR = "or"
    NOT = "not"
    EQUAL = "eq"
    GREATER_THEN = ">"
    LOAD_FROM_CONTEXT = "load_from_context"

    @property
    def handler(self):
        map = {
            Operator.AND: OP_and,
            Operator.OR: OP_or,
            Operator.NOT: OP_not,
            Operator.EQUAL: OP_eq,
            Operator.GREATER_THEN: OP_greater_then,
            Operator.LOAD_FROM_CONTEXT: OP_load_from_context,
        }
        return map[self.value](self.name)
