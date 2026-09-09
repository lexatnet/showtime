"""Фабрики валидаторов argparse для чисел в заданном диапазоне."""

from argparse import ArgumentTypeError


def create_restricted_float(from_value: float, to_value: float):
    """Фабрика типа argparse: float в диапазоне [from_value, to_value].

    Args:
        from_value: нижняя граница диапазона (включительно).
        to_value: верхняя граница диапазона (включительно).
    """

    def restricted_float(value: str) -> float:
        """Проверить, что ``value`` — float в заданном диапазоне.

        Raises:
            ArgumentTypeError: не float или вне диапазона.
        """
        try:
            float_value = float(value)
        except ValueError as error:
            raise ArgumentTypeError(f"{value} not a floating-point literal") from error

        if float_value < from_value or float_value > to_value:
            raise ArgumentTypeError(f"{value} not in range [{from_value}, {to_value}]")
        return float_value

    return restricted_float


def create_restricted_int(from_value: int, to_value: int):
    """Фабрика типа argparse: int в диапазоне [from_value, to_value].

    Args:
        from_value: нижняя граница диапазона (включительно).
        to_value: верхняя граница диапазона (включительно).
    """

    def restricted_int(value: str) -> int:
        """Проверить, что ``value`` — int в заданном диапазоне.

        Raises:
            ArgumentTypeError: не int или вне диапазона.
        """
        try:
            int_value = int(value)
        except ValueError as error:
            raise ArgumentTypeError(f"{value} not a integer literal") from error

        if int_value < from_value or int_value > to_value:
            raise ArgumentTypeError(
                f"{int_value} not in range [{from_value}, {to_value}]"
            )
        return int_value

    return restricted_int


__all__ = ["create_restricted_float", "create_restricted_int"]
