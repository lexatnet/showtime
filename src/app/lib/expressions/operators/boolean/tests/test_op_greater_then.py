import pytest
from ..op_greater_then import OP_greater_then


@pytest.mark.parametrize(
    "arguments,expected",
    [
        ([1, 0], True),
        ([2, 0.5], True),
        ([1, 3], True),
    ],
)
def test_op_eq(arguments, expected):
    op_res = OP_greater_then("op_name").eval(arguments)
    assert op_res == expected
