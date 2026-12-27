from dataclasses import dataclass

from app.lib.dto.component.base import BaseComponentConfig


@dataclass
class BaseSlidesStreamComponentConfig(BaseComponentConfig):
    hooks: dict[str, str]
    #: имена компонентов-источников битов, чьи биты двигают слайды.
    #: ``None`` — все подключённые источники (поведение до появления поля),
    #: ``[]`` — ни один (слайды двигаются только вручную), список — только
    #: перечисленные. Имена, а не вид бита: при двух таймлайнах ``origin``
    #: у них совпадает.
    react_to: list[str] | None = None
