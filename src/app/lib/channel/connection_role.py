"""Роли компонента в линке: источник или приёмник."""

from enum import StrEnum, auto


class ConnectionRole(StrEnum):
    """Роль компонента в линке (из config.connections).

    SOURCE — компонент-источник: от него сигналы идут к приёмнику.
    TARGET — компонент-приёмник: принимает сигналы источника.
    """

    SOURCE = auto()
    TARGET = auto()
