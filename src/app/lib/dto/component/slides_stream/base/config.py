from dataclasses import dataclass

from app.lib.code_policy import CodePolicy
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
    #: путь к Python-модулю контроллера (доверенный код): единственный
    #: источник выбора в этом режиме, несовместим с ``queue`` и
    #: selection-хуками. Загружается только после согласия на код.
    controller: str | None = None
    #: политика исполнения кода хуков; заполняется
    #: ``Config.apply_code_policy`` до создания компонента, в JSON не пишется
    code: CodePolicy | None = None
