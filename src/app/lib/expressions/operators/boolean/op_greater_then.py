from ..base_operator import BaseOperator


class OP_greater_then(BaseOperator):
    def eval(self, arguments):
        return arguments[0] > arguments[1]
