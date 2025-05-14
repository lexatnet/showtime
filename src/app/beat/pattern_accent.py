from fractions import Fraction
from dataclasses import dataclass


@dataclass
class PatternAccent:
    value: Fraction
    __slots__ = ["value"]

    def __setattr__(self, prop, val):
        super().__setattr__(prop, val)
        if prop == "value":
            self.validate_value(val)
        super().__setattr__(prop, val)

    def validate_value(self, value: Fraction):
        if value < 0:
            raise ValueError(f"{self.__class__.__name__}: should be positive")
        if value.numerator > value.denominator:
            raise ValueError(f"{self.__class__.__name__}: value between 0 and 1")

    def __float__(self):
        return float(self.value)


__all__ = [
    "PatternAccent",
]
