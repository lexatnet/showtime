from marshmallow import ValidationError, fields, post_load, validates_schema

from app.lib.config.component.base.schema import (
    SLIDES_STREAM_HOOK_NAMES,
    BaseComponentConfigSchema,
    hooks_field,
)
from app.lib.config.component.slides_stream.base.queue_schema import QueueSchema
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)

#: хуки, которые сами выбирают слайд; вместе с ``queue`` дают две правды
QUEUE_SELECTION_HOOKS = ("on_prediction", "on_recept_beat")


class BaseSlidesStreamComponentConfigSchema(BaseComponentConfigSchema):
    hooks = hooks_field(SLIDES_STREAM_HOOK_NAMES)
    # None (поле не задано) — все источники, [] — ни один, список — имена
    react_to = fields.List(fields.Str(), load_default=None, allow_none=True)
    queue = fields.Nested(QueueSchema, load_default=None, allow_none=True)

    @validates_schema
    def _validate_queue_conflicts(self, data, **kwargs):
        """``queue`` несовместима со вторым источником выбора (D23).

        ``on_after_metadata_loaded`` разрешён: он наблюдательный и
        исполняется после сборки библиотеки и топиков.
        """
        if data.get("queue") is None:
            return
        hooks = data.get("hooks") or {}
        conflicts = sorted(name for name in QUEUE_SELECTION_HOOKS if name in hooks)
        if conflicts:
            raise ValidationError(
                {
                    "hooks": [
                        "queue is incompatible with selection hooks: "
                        f"{', '.join(conflicts)}"
                    ]
                }
            )

    @post_load
    def _to_obj(self, data, **kwargs) -> BaseSlidesStreamComponentConfig:
        return BaseSlidesStreamComponentConfig(**data)
