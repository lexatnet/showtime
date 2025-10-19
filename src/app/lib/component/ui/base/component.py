from lib.component.base import BaseComponent
from lib.dto.component.ui.base.config import BaseUIComponentConfig


from typing import TypeVar

T = TypeVar("T")


class BaseUIComponent[T: BaseUIComponentConfig](BaseComponent[T]):
    pass


__all__ = ["BaseUIComponent"]
