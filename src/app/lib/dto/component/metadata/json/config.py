from dataclasses import dataclass

from app.lib.dto.component.metadata.base.config import (
    BaseMetadataComponentConfig,
)


@dataclass
class JsonMetadataComponentConfig(BaseMetadataComponentConfig):
    path: str
    #: пакет обмена: метаданные только для чтения. Ставится
    #: загрузчиком пакета, поле не сериализуется из JSON конфига.
    read_only: bool = False
    #: пакет обмена: идентификаторы метаданных относительны этому корню
    #: (пути слайдов в пакете переносимы между машинами). ``None`` —
    #: идентификаторы абсолютные, поведение обычного конфига.
    base_path: str | None = None


__all__ = [
    "JsonMetadataComponentConfig",
]
