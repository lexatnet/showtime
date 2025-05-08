from ..base_operator import BaseOperator


class OP_and(BaseOperator):
    def eval(self, arguments):
        return all(arguments)
