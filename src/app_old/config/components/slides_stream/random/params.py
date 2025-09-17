from dataclasses import dataclass
from marshmallow import Schema, ValidationError, fields


@dataclass
class Params:
    hooks: dict


class ParamsSchema(Schema):
    hooks = fields.Dict()

    def load(self, *args, **kwargs) -> Params:
        data = super().load(*args, **kwargs)
        return Params(**data)
