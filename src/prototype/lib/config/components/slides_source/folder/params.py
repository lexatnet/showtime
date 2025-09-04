from enum import StrEnum
from dataclasses import dataclass
from marshmallow import Schema, ValidationError, fields

DEFAULT_SLIDES_EXTENSIONS = ["jpg", "jpeg", "png", "gif", "bmp", "tiff", "tif"]


@dataclass
class Params:
    path: str
    slides_extensions: list[str]
    hooks: dict


class ParamsSchema(Schema):
    path = fields.String()
    slides_extensions = fields.List(fields.String())
    hooks = fields.Dict()

    def load(self, *args, **kwargs) -> Params:
        data = super().load(*args, **kwargs)
        return Params(**data)
