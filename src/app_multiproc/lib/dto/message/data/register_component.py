from dataclasses import dataclass


@dataclass
class RegisterComponentData:
    host: str
    component: str


__all__ = [
    "RegisterComponentData",
]
