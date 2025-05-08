import pytest

from ..op_load_from_context import OP_load_from_context


@pytest.mark.skip(reason="TODO")
@pytest.mark.parametrize(
    "case",
    [
        {
            "arguments": "",
            "context": "",
            "expected": "",
        },
    ],
)
def test_op_load_from_context(case):
    op_res = OP_load_from_context("op_name").eval(
        arguments=case["arguments"],
        context=case["context"],
    )
    assert op_res == case["expected"]
