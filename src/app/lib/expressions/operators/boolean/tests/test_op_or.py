import pytest
from ..op_or import OP_or


@pytest.mark.parametrize(
    "arguments,expected",
    [
        ([True, True], True),
        ([True, False], True),
        ([False, False], False),
    ],
)
def test_op_or(arguments, expected):
    op_res = OP_or("op_name").eval(arguments)
    assert op_res == expected
