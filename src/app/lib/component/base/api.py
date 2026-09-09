"""Базовый API-слой компонента: исполнение hook-скриптов конфигурации."""

from typing import Any, Generic, TypeVar

C = TypeVar("C")
L = TypeVar("L", bound=Any)


class BaseComponentAPI(Generic[C, L]):  # pylint: disable=too-few-public-methods
    """Базовый класс API компонента.

    Хранит ссылку на компонент-владелец, логгер и параметры хуков из
    конфигурации. Подклассы добавляют методы-хуки, исполняющие
    пользовательские скрипты в контексте компонента.
    """

    def __init__(self, component: C, logger: L, params: dict) -> None:
        """Сохранить компонент, логгер и параметры хуков.

        Args:
            component: компонент-владелец API.
            logger: адаптер логгера компонента.
            params: словарь параметров хуков из конфигурации.
        """
        self.component = component
        self.logger = logger
        self._params = params


__all__ = ["BaseComponentAPI"]
