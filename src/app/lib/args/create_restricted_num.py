from argparse import ArgumentTypeError


def create_restricted_float(from_value: float, to_value: float):
    def restricted_float(value):
        try:
            value = float(value)
        except ValueError as error:
            raise ArgumentTypeError(f"{value} not a floating-point literal") from error

        if value < from_value or value > to_value:
            raise ArgumentTypeError("{x} not in range [{from_value}, {to_value}]")
        return value

    return restricted_float


def create_restricted_int(from_value: int, to_value: int):
    def restricted_int(value):
        try:
            value = int(value)
        except ValueError as error:
            raise ArgumentTypeError(f"{value} not a integer literal") from error

        if value < from_value or value > to_value:
            raise ArgumentTypeError("{x} not in range [{from_value}, {to_value}]")
        return value

    return restricted_int


__all__ = ["create_restricted_float", "create_restricted_int"]
