import logging

from marshmallow import Schema, fields
from marshmallow.validate import OneOf

logger = logging.getLogger(__name__)

# hook-события, потребляемые рантаймом (slides_stream/base/api.py)
SLIDES_STREAM_HOOK_NAMES = [
    "on_after_metadata_loaded",
    "on_prediction",
    "on_recept_beat",
]


def hooks_field(hook_names: list[str]) -> fields.Dict:
    return fields.Dict(
        keys=fields.String(validate=OneOf(hook_names)),
        values=fields.String(),
    )


class BaseComponentConfigSchema(Schema):
    name = fields.String(required=True)
    type = fields.String(required=True)
