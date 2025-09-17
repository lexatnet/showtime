from dataclasses import dataclass
from marshmallow import Schema


@dataclass
class Params:
    pass


class ParamsSchema(Schema):

    def load(self, *args, **kwargs) -> Params:
        data = super().load(*args, **kwargs)
        return Params(**data)
