import logging
from marshmallow import Schema, ValidationError, fields


logger = logging.getLogger(__name__)


class BaseComponentConfigSchema(Schema):
    name = fields.String()
    type = fields.String()

    # def create_beats_stream_params(self, params_type: BeatsStreamType, params: dict):
    #     _map = {BeatsStreamType.TIMELINE: TimelineParamsSchema}
    #     schema = _map[params_type]()
    #     return schema.load(params)

    # def load(self, *args, **kwargs) -> Params:
    #     try:
    #         data = super().load(*args, **kwargs)
    #         params_type = BeatsStreamType(data["type"])

    #         return Params(
    #             type=params_type,
    #             params=self.create_beats_stream_params(
    #                 params_type=params_type, params=data["params"]
    #             ),
    #         )
    #     except ValidationError as error:
    #         logger.error(error)
    #         raise error
