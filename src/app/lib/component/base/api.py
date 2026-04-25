from functools import wraps
from typing import Generic, TypeVar

from app.lib.expressions import Context, ContextValue, Script

from .component import BaseComponent, BaseComponentLoggerAdapter

C = TypeVar("C", bound=BaseComponent)
L = TypeVar("L", bound=BaseComponentLoggerAdapter)


class BaseComponentAPI(Generic[C, L]):
    def __init__(self, component: C, logger: L, params: dict) -> None:
        self.component = component
        self.logger = logger
        self.logger.warning(
            "Params %s",
            params,
        )
        self._params = params


__all__ = ["BaseComponentAPI"]
