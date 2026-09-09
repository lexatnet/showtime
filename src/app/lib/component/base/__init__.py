"""Базовые классы компонентов: компонент и его API."""

from .api import BaseComponentAPI
from .component import BaseComponent, BaseComponentLoggerAdapter

__all__ = [
    "BaseComponent",
    "BaseComponentAPI",
    "BaseComponentLoggerAdapter",
]
