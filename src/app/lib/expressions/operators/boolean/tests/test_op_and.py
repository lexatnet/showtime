import pytest
from ..op_and import OP_and


@pytest.mark.parametrize(
    "arguments,expected",
    [
        ([True, True], True),
        ([True, False], False),
        ([False, False], False),
    ],
)
def test_op_and(arguments, expected):
    op_res = OP_and("op_name").eval(arguments)
    assert op_res == expected
