"""Тесты фабрик валидаторов argparse (create_restricted_num)."""

from argparse import ArgumentTypeError

import pytest

from app.lib.args.create_restricted_num import (
    create_restricted_float,
    create_restricted_int,
)


class TestRestrictedFloat:
    """create_restricted_float: границы, валидные и невалидные значения."""

    def test_returns_float_inside_range(self):
        validator = create_restricted_float(-1.0, 1.0)

        assert validator("0.5") == 0.5

    def test_boundaries_are_inclusive(self):
        validator = create_restricted_float(0.0, 2.0)

        assert validator("0") == 0.0
        assert validator("2") == 2.0

    def test_below_range_raises(self):
        validator = create_restricted_float(0.0, 1.0)

        with pytest.raises(ArgumentTypeError, match="not in range"):
            validator("-0.1")

    def test_above_range_raises(self):
        validator = create_restricted_float(0.0, 1.0)

        with pytest.raises(ArgumentTypeError, match="not in range"):
            validator("1.1")

    def test_not_a_float_raises(self):
        validator = create_restricted_float(0.0, 1.0)

        with pytest.raises(ArgumentTypeError, match="not a floating-point"):
            validator("abc")


class TestRestrictedInt:
    """create_restricted_int: границы, валидные и невалидные значения."""

    def test_returns_int_inside_range(self):
        validator = create_restricted_int(1, 10)

        assert validator("5") == 5

    def test_boundaries_are_inclusive(self):
        validator = create_restricted_int(1, 10)

        assert validator("1") == 1
        assert validator("10") == 10

    def test_below_range_raises(self):
        validator = create_restricted_int(1, 10)

        with pytest.raises(ArgumentTypeError, match="not in range"):
            validator("0")

    def test_above_range_raises(self):
        validator = create_restricted_int(1, 10)

        with pytest.raises(ArgumentTypeError, match="not in range"):
            validator("11")

    def test_not_an_int_raises(self):
        validator = create_restricted_int(1, 10)

        with pytest.raises(ArgumentTypeError, match="not a integer"):
            validator("1.5")
