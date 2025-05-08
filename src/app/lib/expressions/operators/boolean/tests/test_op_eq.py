import pytest
from ..op_eq import OP_eq


@pytest.mark.parametrize(
    "arguments,expected",
    [
        ([True, True], True),
        ([True, False], False),
        ([False, False], True),
    ],
)
def test_op_eq(arguments, expected):
    op_res = OP_eq("op_name").eval(arguments)
    assert op_res == expected
