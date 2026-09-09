"""Базовый UI-компонент: обобщает BaseComponent по конфигу UI."""

from typing import TypeVar

from app.lib.component.base import BaseComponent
from app.lib.dto.component.ui.base.config import BaseUIComponentConfig

T = TypeVar("T")


# pylint: disable-next=too-few-public-methods
class BaseUIComponent[T: BaseUIComponentConfig](BaseComponent[T]):
    """Базовый класс UI-компонентов, параметризованный типом конфига."""


__all__ = ["BaseUIComponent"]
