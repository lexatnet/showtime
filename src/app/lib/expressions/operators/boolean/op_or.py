from ..base_operator import BaseOperator


class OP_or(BaseOperator):
    def eval(self, arguments):
        return any(arguments)
