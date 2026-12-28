from marshmallow import (
    ValidationError,
    fields,
    post_load,
    pre_load,
    validates_schema,
)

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
    # путь к модулю контроллера: строка либо объект ``{"path": ...}``
    # (вторую форму понимает загрузчик пакета до строгой схемы)
    controller = fields.Str(load_default=None, allow_none=True)

    @pre_load
    def _normalize_controller(self, data, **kwargs):
        """Свести объект ``{"path": ...}`` к строке пути."""
        if not isinstance(data, dict):
            return data
        raw = data.get("controller")
        if not isinstance(raw, dict):
            return data
        extra = sorted(set(raw) - {"path"})
        path = raw.get("path")
        if extra or not isinstance(path, str) or not path:
            raise ValidationError(
                {
                    "controller": [
                        "controller must be a path string or an object "
                        "with only 'path'"
                    ]
                }
            )
        normalized = dict(data)
        normalized["controller"] = path
        return normalized

    @validates_schema
    def _validate_queue_conflicts(self, data, **kwargs):
        """``queue`` несовместима со вторым источником выбора.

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

    @validates_schema
    def _validate_controller_conflicts(self, data, **kwargs):
        """Контроллер — единственный источник выбора рядом с ним.

        ``queue`` и selection-хуки выбирают сами, контроллер тоже:
        два источника дают две правды. ``on_after_metadata_loaded``
        разрешён — он наблюдательный.
        """
        if not data.get("controller"):
            return
        if data.get("queue") is not None:
            raise ValidationError(
                {
                    "queue": [
                        "controller is incompatible with queue: "
                        "two selection sources"
                    ]
                }
            )
        hooks = data.get("hooks") or {}
        conflicts = sorted(name for name in QUEUE_SELECTION_HOOKS if name in hooks)
        if conflicts:
            raise ValidationError(
                {
                    "hooks": [
                        "controller is incompatible with selection hooks: "
                        f"{', '.join(conflicts)}"
                    ]
                }
            )

    @post_load
    def _to_obj(self, data, **kwargs) -> BaseSlidesStreamComponentConfig:
        return BaseSlidesStreamComponentConfig(**data)
