"""DTO чанка огибающей для осциллограммы."""

from dataclasses import dataclass


@dataclass(slots=True)
class WaveformChunkData:
    """Одна точка истории осциллограммы и необязательный акцент бита.

    envelope — пиковая огибающая чанка (список значений 0..1);
    beat_accent — акцент распознанного бита, если он приходится на этот
    же чанк, иначе None. Бит и точка волны относятся к одному участку
    сигнала, поэтому отдельная синхронизация не нужна.
    """

    envelope: list[float]
    beat_accent: float | None = None


__all__ = ["WaveformChunkData"]
