from dataclasses import dataclass


@dataclass
class RedirectData:
    target: str
    message: str


__all__ = [
    "RedirectData",
]
