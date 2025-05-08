import pytest
from ..expression import Expression


def test_simple_expression():
    expr_res = Expression({"operator": "and", "arguments": [True, True]}).eval(
        context=None
    )
    assert expr_res == True


def test_nested_expression():
    expr_res = Expression(
        {
            "operator": "and",
            "arguments": [True, {"operator": "or", "arguments": [False, False]}],
        }
    ).eval(context=None)
    assert expr_res == False
