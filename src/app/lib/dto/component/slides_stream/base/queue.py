"""DTO декларативной политики очереди ``slides_stream`` (секция ``queue``).

Чистые dataclass-конфиги без Qt и без marshmallow: их создаёт схема
(``config/component/slides_stream/base/queue_schema.py``), читает
селектор (``component/slides_stream/base/queue_policy.py``). Имена полей
совпадают с JSON-контрактом, кроме ``then``: действие правила
(``weight_multiply``/``weight_add``/``weight_set``) разложено на
``action``/``value``, а ``topic`` вынесен на верхний уровень правила.
"""

from dataclasses import dataclass, field

#: порядок библиотеки: по пути (детерминизм) или как отдал источник
LIBRARY_ORDERS = ("path", "source")
#: ``repeat`` топика: целое >= 1 или повтор по рейтингу слайда
REPEAT_BY_RATE = "rate"
#: области действия правил
RULE_SCOPES = ("beat", "window")
#: действия правил (ровно одно в ``then``)
WEIGHT_MULTIPLY = "weight_multiply"
WEIGHT_ADD = "weight_add"
WEIGHT_SET = "weight_set"
WEIGHT_ACTIONS = (WEIGHT_MULTIPLY, WEIGHT_ADD, WEIGHT_SET)
#: сроки жизни window-правила
RESET_ON_HIT = "on_hit"
RESET_NEVER = "never"
RESET_AFTER_N = "after_n"
RESET_DECAY = "decay"
RULE_RESETS = (RESET_ON_HIT, RESET_NEVER, RESET_AFTER_N, RESET_DECAY)
#: условия beat-правила (сравниваются с данными текущего бита)
BEAT_WHEN_KEYS = (
    "origin",
    "source",
    "accent_min",
    "accent_max",
    "part_min",
    "part_max",
)
#: условия window-правила (смотрят на последние коммиты выборов)
WINDOW_WHEN_KEYS = ("topic_absent", "topic_present")
#: `decay` по умолчанию: множитель за показ и порог остатка коррекции
DEFAULT_DECAY_FACTOR = 0.5
DEFAULT_DECAY_FLOOR = 1.01


@dataclass(frozen=True)
class LibraryConfig:
    """Порядок библиотеки: уникальные слайды и ее перемешивание.

    ``order``: ``path`` — сортировка по пути (детерминизм shuffle/seed),
    ``source`` — порядок источника. ``shuffle`` перемешивает библиотеку
    глобальным ``QueueConfig.seed``.
    """

    order: str = "path"
    shuffle: bool = False


@dataclass(frozen=True)
class TopicConfig:
    """Критерии топика: фильтры, повтор и собственный порядок.

    Фильтры объединяются по «И»: ``tags_any`` — хотя бы один тег из списка,
    ``tags_all`` — все, ``tags_none`` — ни одного. Слайд без метаданных
    считается ``tags = []``, ``rate = 0``.
    """

    tags_any: tuple[str, ...] = ()
    tags_all: tuple[str, ...] = ()
    tags_none: tuple[str, ...] = ()
    rate_min: int | None = None
    rate_max: int | None = None
    #: ``True`` — только слайды с ``rate > 0``, ``False`` — только без оценки
    rated: bool | None = None
    #: сколько раз слайд входит в список топика: целое >= 1 или ``"rate"``
    repeat: int | str = 1
    shuffle: bool = False
    #: seed порядка топика; ``None`` — производный от глобального и имени
    seed: int | None = None


@dataclass(frozen=True)
class RuleConfig:
    """Одно правило политики: условие ``when`` и действие над весом топика.

    ``action``/``value`` — разложенный ``then``: ``{action, value, topic}``.
    У ``scope: "window"`` есть срок жизни ``reset`` (см. ``queue_policy``).
    """

    scope: str
    topic: str
    action: str
    value: float
    when: dict = field(default_factory=dict)
    window: int | None = None
    reset: str | None = None
    after_n: int | None = None
    #: ``None`` — взять ``DEFAULT_DECAY_FACTOR``/``DEFAULT_DECAY_FLOOR``
    decay_factor: float | None = None
    decay_floor: float | None = None


@dataclass(frozen=True)
class QueueConfig:
    """Секция ``queue`` целиком: библиотека, топики, веса, pattern, правила.

    ``pattern`` — список имён топиков; позиция показа берётся по
    ``show_counter % len(pattern)``. ``None`` — допустимы все непустые
    топики, выбор по весам.
    """

    seed: int = 1
    library: LibraryConfig = LibraryConfig()
    topics: dict[str, TopicConfig] = field(default_factory=dict)
    weights: dict[str, float] = field(default_factory=dict)
    pattern: tuple[str, ...] | None = None
    rules: tuple[RuleConfig, ...] = ()


__all__ = [
    "BEAT_WHEN_KEYS",
    "DEFAULT_DECAY_FACTOR",
    "DEFAULT_DECAY_FLOOR",
    "LIBRARY_ORDERS",
    "REPEAT_BY_RATE",
    "RESET_AFTER_N",
    "RESET_DECAY",
    "RESET_NEVER",
    "RESET_ON_HIT",
    "RULE_RESETS",
    "RULE_SCOPES",
    "WEIGHT_ACTIONS",
    "WEIGHT_ADD",
    "WEIGHT_MULTIPLY",
    "WEIGHT_SET",
    "WINDOW_WHEN_KEYS",
    "LibraryConfig",
    "QueueConfig",
    "RuleConfig",
    "TopicConfig",
]
