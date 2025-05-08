import pytest
from ..op_not import OP_not


@pytest.mark.parametrize(
    "arguments,expected",
    [
        (
            [
                True,
            ],
            False,
        ),
        (
            [
                False,
            ],
            True,
        ),
    ],
)
def test_op_not(arguments, expected):
    op_res = OP_not("op_name").eval(arguments)
    assert op_res == expected
