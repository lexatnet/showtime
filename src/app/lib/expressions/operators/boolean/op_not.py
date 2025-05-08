from ..base_operator import BaseOperator


class OP_not(BaseOperator):
    def eval(self, arguments):
        return not arguments[0]
