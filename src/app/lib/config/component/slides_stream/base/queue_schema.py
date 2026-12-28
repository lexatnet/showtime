"""Строгая marshmallow-схема секции ``queue`` компонента ``slides_stream``.

Схема — единственное место, где конфиг ``queue`` попадает в DTO
(``app.lib.dto.component.slides_stream.base.queue``). Проверки здесь
намеренно жёсткие: опечатка в имени топика в ``pattern``/``then`` иначе
дошла бы до рантайма и молча выключила правило или показала не тот слайд.
"""

from marshmallow import Schema, ValidationError, fields, post_load, validates_schema
from marshmallow.validate import Length, OneOf, Range

from app.lib.dto.component.slides_stream.base.queue import (
    BEAT_WHEN_KEYS,
    LIBRARY_ORDERS,
    REPEAT_BY_RATE,
    RESET_AFTER_N,
    RESET_DECAY,
    RESET_ON_HIT,
    RULE_RESETS,
    RULE_SCOPES,
    WEIGHT_ACTIONS,
    WEIGHT_SET,
    WINDOW_WHEN_KEYS,
    LibraryConfig,
    QueueConfig,
    RuleConfig,
    TopicConfig,
)

_BEAT_ORIGIN_KEYS = ("origin", "source")
_BEAT_VALUE_KEYS = ("accent_min", "accent_max", "part_min", "part_max")


def _is_number(value) -> bool:
    """Число ли это (bool не считается числом)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_str_list(value, *, attr: str) -> list[str]:
    """Список непустых строк; пустой список бессмыслен как фильтр."""
    if not isinstance(value, list):
        raise ValidationError(f"{attr} must be a list of strings")
    for item in value:
        if not isinstance(item, str) or not item:
            raise ValidationError(f"{attr} must be a list of non-empty strings")
    return list(value)


class LibrarySchema(Schema):
    """Порядок библиотеки и её перемешивание."""

    order = fields.String(load_default="path", validate=OneOf(LIBRARY_ORDERS))
    shuffle = fields.Boolean(load_default=False)

    @post_load
    def _to_obj(self, data, **kwargs) -> LibraryConfig:
        return LibraryConfig(**data)


class RepeatField(fields.Raw):
    """``repeat`` топика: целое >= 1 или ``"rate"``.

    Строка ``"rate"`` означает «столько раз, сколько рейтинг слайда»
    (``rate`` ``None``/0 → 1). Остальные значения отвергаются: ``repeat: 0``
    дал бы пустой топик, а ``"2"`` — неявное приведение типа.
    """

    def _deserialize(self, value, attr, data, **kwargs):
        if isinstance(value, bool):
            raise ValidationError(
                f"{attr} must be an integer >= 1 or {REPEAT_BY_RATE!r}"
            )
        if isinstance(value, str):
            if value != REPEAT_BY_RATE:
                raise ValidationError(
                    f"{attr} must be {REPEAT_BY_RATE!r} or an integer >= 1"
                )
            return value
        if not isinstance(value, int) or value < 1:
            raise ValidationError(
                f"{attr} must be an integer >= 1 or {REPEAT_BY_RATE!r}"
            )
        return value


class TopicSchema(Schema):
    """Критерии топика: фильтры, повтор, свой порядок."""

    tags_any = fields.List(fields.String(), load_default=list)
    tags_all = fields.List(fields.String(), load_default=list)
    tags_none = fields.List(fields.String(), load_default=list)
    rate_min = fields.Integer(allow_none=True, load_default=None)
    rate_max = fields.Integer(allow_none=True, load_default=None)
    rated = fields.Boolean(allow_none=True, load_default=None)
    repeat = RepeatField(load_default=1)
    shuffle = fields.Boolean(load_default=False)
    seed = fields.Integer(allow_none=True, load_default=None)

    @validates_schema
    def _validate_filters(self, data, **kwargs):
        for attr in ("tags_any", "tags_all", "tags_none"):
            if attr in data:
                data[attr] = _validate_str_list(data[attr], attr=attr)
        rate_min = data.get("rate_min")
        rate_max = data.get("rate_max")
        if rate_min is not None and rate_max is not None and rate_min > rate_max:
            raise ValidationError({"rate_max": ["rate_max must be >= rate_min"]})

    @post_load
    def _to_obj(self, data, **kwargs) -> TopicConfig:
        for attr in ("tags_any", "tags_all", "tags_none"):
            data[attr] = tuple(data.get(attr) or ())
        return TopicConfig(**data)


class RuleSchema(Schema):
    """Правило политики: ``scope``, ``when``, ``then`` и срок жизни.

    ``then`` разложен загрузчиком в ``topic``/``action``/``value``: ровно
    одно действие на правило — иначе порядок применения теряет смысл.
    """

    scope = fields.String(required=True, validate=OneOf(RULE_SCOPES))
    when = fields.Method("_dump_when", deserialize="_load_when", required=True)
    then = fields.Method("_dump_then", deserialize="_load_then", required=True)
    window = fields.Integer(allow_none=True, load_default=None, validate=Range(min=1))
    reset = fields.String(
        allow_none=True, load_default=None, validate=OneOf(RULE_RESETS)
    )
    after_n = fields.Integer(allow_none=True, load_default=None, validate=Range(min=1))
    decay_factor = fields.Float(
        allow_none=True, load_default=None, validate=Range(min=0.0, max=1.0)
    )
    decay_floor = fields.Float(
        allow_none=True, load_default=None, validate=Range(min=1.0)
    )

    def _load_when(self, value) -> dict:
        if not isinstance(value, dict):
            raise ValidationError("when must be an object")
        return dict(value)

    def _dump_when(self, obj) -> dict:
        return dict(obj.when)

    def _load_then(self, value) -> dict:
        if not isinstance(value, dict):
            raise ValidationError("then must be an object")
        actions = [key for key in value if key in WEIGHT_ACTIONS]
        unknown = [key for key in value if key not in WEIGHT_ACTIONS + ("topic",)]
        if unknown:
            raise ValidationError([f"Unknown then key: {unknown[0]}"])
        if "topic" not in value:
            raise ValidationError("then.topic is required")
        if not isinstance(value["topic"], str) or not value["topic"]:
            raise ValidationError("then.topic must be a non-empty string")
        if len(actions) != 1:
            raise ValidationError(
                "then must contain exactly one weight action "
                f"({', '.join(WEIGHT_ACTIONS)})"
            )
        action = actions[0]
        amount = value[action]
        if not _is_number(amount):
            raise ValidationError(f"then.{action} must be a number")
        if amount < 0:
            raise ValidationError(f"then.{action} must not be negative")
        return {"topic": value["topic"], "action": action, "value": float(amount)}

    def _dump_then(self, obj) -> dict:
        return {"topic": obj.topic, obj.action: obj.value}

    @validates_schema
    def _validate_rule(self, data, **kwargs):
        scope = data.get("scope")
        when = data.get("when", {})
        then = data.get("then", {})
        reset = data.get("reset")
        if scope == "beat":
            self._validate_beat_rule(when, data)
            return
        self._validate_window_rule(when, data, reset=reset, action=then.get("action"))

    @staticmethod
    def _validate_beat_rule(when: dict, data: dict) -> None:
        for key in when:
            if key not in BEAT_WHEN_KEYS:
                raise ValidationError({"when": [f"Unknown beat condition: {key}"]})
        for key in ("window", "reset", "after_n", "decay_factor", "decay_floor"):
            if data.get(key) is not None:
                raise ValidationError(
                    {
                        key: [
                            "Only window-scope rules have a lifetime; beat rules "
                            "apply to the current show only"
                        ]
                    }
                )
        for key in _BEAT_ORIGIN_KEYS:
            if key in when:
                _validate_str_list(when[key], attr=f"when.{key}")
        for key in _BEAT_VALUE_KEYS:
            if key in when:
                if not _is_number(when[key]) or not 0.0 <= when[key] <= 1.0:
                    raise ValidationError(
                        {"when": [f"when.{key} must be a number in 0..1"]}
                    )
        # accent у таймлайна и распознанного аудио — разные величины
        if any(key in when for key in _BEAT_VALUE_KEYS) and "origin" not in when:
            raise ValidationError(
                {"when": ["origin is required when accent/part conditions are used"]}
            )
        for low, high in (("accent_min", "accent_max"), ("part_min", "part_max")):
            if low in when and high in when and when[low] > when[high]:
                raise ValidationError({"when": [f"when.{high} must be >= when.{low}"]})

    @staticmethod
    def _validate_window_rule(when: dict, data: dict, *, reset, action) -> None:
        for key in when:
            if key not in WINDOW_WHEN_KEYS:
                raise ValidationError({"when": [f"Unknown window condition: {key}"]})
        if len(when) != 1:
            raise ValidationError(
                {
                    "when": [
                        "window rule needs exactly one of topic_absent/topic_present"
                    ]
                }
            )
        key, topic = next(iter(when.items()))
        if not isinstance(topic, str) or not topic:
            raise ValidationError({"when": [f"when.{key} must be a non-empty string"]})
        if data.get("window") is None:
            raise ValidationError(
                {"window": ["window is required for window-scope rules"]}
            )
        reset_effective = reset or RESET_ON_HIT
        if reset_effective == RESET_AFTER_N and data.get("after_n") is None:
            raise ValidationError(
                {"after_n": ["after_n is required for reset: after_n"]}
            )
        if reset_effective != RESET_AFTER_N and data.get("after_n") is not None:
            raise ValidationError(
                {"after_n": ["after_n is only used with reset: after_n"]}
            )
        decay_fields = ("decay_factor", "decay_floor")
        if reset_effective != RESET_DECAY and any(
            data.get(key) is not None for key in decay_fields
        ):
            raise ValidationError(
                {decay_fields[0]: ["decay_factor/decay_floor need reset: decay"]}
            )
        if reset_effective == RESET_DECAY and action == WEIGHT_SET:
            raise ValidationError(
                {"then": ["weight_set cannot decay: use weight_multiply or weight_add"]}
            )

    @post_load
    def _to_obj(self, data, **kwargs) -> RuleConfig:
        then = data.pop("then")
        reset = data.get("reset")
        if data.get("scope") == "window" and reset is None:
            data["reset"] = RESET_ON_HIT
        return RuleConfig(
            topic=then["topic"], action=then["action"], value=then["value"], **data
        )


class QueueSchema(Schema):
    """Секция ``queue``: библиотека, топики, веса, ``pattern``, правила."""

    seed = fields.Integer(load_default=1)
    library = fields.Nested(LibrarySchema, load_default=LibraryConfig())
    topics = fields.Dict(
        keys=fields.String(validate=Length(min=1)),
        values=fields.Nested(TopicSchema),
        required=True,
    )
    weights = fields.Dict(
        keys=fields.String(),
        values=fields.Float(validate=Range(min=0.0)),
        load_default=dict,
    )
    pattern = fields.List(
        fields.String(validate=Length(min=1)), allow_none=True, load_default=None
    )
    rules = fields.List(fields.Nested(RuleSchema), load_default=list)

    @validates_schema
    def _validate_references(self, data, **kwargs):
        topics = data.get("topics") or {}
        if not topics:
            raise ValidationError({"topics": ["At least one topic is required"]})
        for name in data.get("weights") or {}:
            if name not in topics:
                raise ValidationError(
                    {"weights": [f"Unknown topic in weights: {name}"]}
                )
        pattern = data.get("pattern")
        if pattern is not None:
            if not pattern:
                raise ValidationError({"pattern": ["pattern must not be empty"]})
            for name in pattern:
                if name not in topics:
                    raise ValidationError(
                        {"pattern": [f"Unknown topic in pattern: {name}"]}
                    )
            if len(pattern) > len(topics) * 64:
                raise ValidationError({"pattern": ["pattern is unreasonably long"]})
        for index, rule in enumerate(data.get("rules") or []):
            if rule.topic not in topics:
                raise ValidationError(
                    {
                        "rules": [
                            f"rules[{index}].then.topic: unknown topic {rule.topic}"
                        ]
                    }
                )
            when = rule.when
            for key, topic_name in when.items():
                if key in WINDOW_WHEN_KEYS and topic_name not in topics:
                    raise ValidationError(
                        {
                            "rules": [
                                f"rules[{index}].when.{key}: unknown topic {topic_name}"
                            ]
                        }
                    )

    @post_load
    def _to_obj(self, data, **kwargs) -> QueueConfig:
        rules = tuple(data.get("rules") or ())
        pattern = data.get("pattern")
        return QueueConfig(
            seed=data["seed"],
            library=data["library"],
            topics=dict(data["topics"]),
            weights=dict(data.get("weights") or {}),
            pattern=tuple(pattern) if pattern is not None else None,
            rules=rules,
        )


__all__ = [
    "LibrarySchema",
    "QueueSchema",
    "RepeatField",
    "RuleSchema",
    "TopicSchema",
]
