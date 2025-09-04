from dataclasses import dataclass


@dataclass
class RedirectData:
    target: str
    message: str
