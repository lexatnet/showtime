import pytest

from ..context import Context


@pytest.fixture
def context():
    return Context()


@pytest.mark.parametrize(
    "case",
    [
        {
            "key": "1",
            "value": "2",
        },
        {
            "key": "1",
            "value": 2,
        },
        {
            "key": "1",
            "value": 2.0,
        },
    ],
)
def test_valid(context, case):
    context.add(case["key"], case["value"])
    assert context.get(case["key"]) == case["value"]


@pytest.mark.parametrize(
    "case",
    [
        {
            "map": [
                {
                    "key": "1",
                    "value": "2",
                }
            ],
            "expect": {"1": "2"},
        },
    ],
)
def test_to_dict(context, case):
    for i in case["map"]:
        context.add(i["key"], i["value"])
    assert dict(context.items()) == case["expect"]


@pytest.mark.parametrize(
    "case",
    [
        {
            "key": 1,
            "value": "",
            "exception_type": Exception,
            "exception_message": "Only string keys allowed",
        },
    ],
)
def test_add_invalid(context, case):
    with pytest.raises(case["exception_type"]) as excinfo:
        context.add(case["key"], case["value"])

    assert case["exception_message"] in str(excinfo.value)


@pytest.mark.parametrize(
    "case",
    [
        {
            "add_key": "1",
            "value": "2",
            "get_key": "3",
            "expected": None,
        },
    ],
)
def test_context_get_invalid_key(context, case):
    context.add(case["add_key"], case["value"])

    assert context.get(case["get_key"]) == case["expected"]
