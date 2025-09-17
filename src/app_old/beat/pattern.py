from dataclasses import dataclass, field
from fractions import Fraction
from typing import Optional
import uuid
from app.beat.beat import Beat

# from marshmallow import Schema, fields, post_load

from app.beat.pattern_accent import PatternAccent
from app.beat.pattern_part import PatternPart


# class PatternSchema(Schema):
#     name = fields.String()
#     depth = fields.Integer()
#     length = fields.Integer()
#     structure = fields.List(fields.Integer())

#     @post_load
#     def load_params(self, data, **kwargs):
#         return Pattern(**data)


@dataclass
class Pattern:
    id: str
    name: str
    depth: int
    length: int
    structure: list[int]
    __slots__ = ["name", "depth", "length", "structure", "id"]

    def __setattr__(self, prop, val):
        super().__setattr__(prop, val)
        if prop == "length":
            self.validate_length(val)
        if prop == "depth":
            self.validate_depth(val)
        super().__setattr__(prop, val)

    def validate_depth(self, value: int):
        if value < 0:
            raise ValueError(f"{self.__class__.__name__}: depth should greater then 0")
        try:
            if value > self.length:
                raise ValueError(
                    f"{self.__class__.__name__}: depth should be less or equal length"
                )
        except AttributeError:
            pass

    def validate_length(self, value: int):
        if value < 0:
            raise ValueError(f"{self.__class__.__name__}: length should greater then 0")
        try:
            if self.depth > value:
                raise ValueError(
                    f"{self.__class__.__name__}: depth should be less or equal length"
                )
        except AttributeError:
            pass

    def accent(self, beat_index):
        return PatternAccent(
            value=Fraction(
                numerator=self.structure[beat_index], denominator=self.depth
            ),
        )

    def part(self, beat_index):
        return PatternPart(
            value=Fraction(numerator=beat_index, denominator=self.length)
        )

    def has_beat(self, beat_index):
        return beat_index < self.length

    def beat(self, beat_index):
        if self.has_beat(beat_index):
            return Beat(
                pattern_id=self.id,
                pattern_name=self.name,
                pattern_part=self.part(beat_index=beat_index),
                pattern_accent=self.accent(beat_index=beat_index),
            )
        return None


__all__ = [
    "Pattern",
]
