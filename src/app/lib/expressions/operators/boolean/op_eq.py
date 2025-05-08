from ..base_operator import BaseOperator


class OP_eq(BaseOperator):
    def eval(self, arguments):
        return arguments[0] == arguments[1]
