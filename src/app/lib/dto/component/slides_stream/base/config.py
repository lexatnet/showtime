from dataclasses import dataclass

from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.component.slides_stream.base.queue import QueueConfig


@dataclass
class BaseSlidesStreamComponentConfig(BaseComponentConfig):
    hooks: dict[str, str]
    #: имена компонентов-источников битов, чьи биты двигают слайды.
    #: ``None`` — все подключённые источники (поведение до появления поля),
    #: ``[]`` — ни один (слайды двигаются только вручную), список — только
    #: перечисленные. Имена, а не вид бита: при двух таймлайнах ``origin``
    #: у них совпадает.
    react_to: list[str] | None = None
    #: декларативная политика показа (см. DTO ``QueueConfig``): выбор топика
    #: по ``pattern``/весам с правилами. ``None`` — старое поведение:
    #: плоский плейлист. Несовместима с selection-хуками и контроллером.
    queue: QueueConfig | None = None
