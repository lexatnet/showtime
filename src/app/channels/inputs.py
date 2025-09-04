from app.channels.message_type import MessageType
from .input import Input


class Inputs:
    def __init__(self, slots: list[Input]):
        self._inputs = slots
        self._by_name = None

    def __iter__(self):
        return iter(self._inputs)

    @property
    def by_name(self):
        if self._by_name is None:
            self._by_name: dict[MessageType, Input] = {}
            for slot in self._inputs:
                self._by_name[slot.name] = slot
        return self._by_name

    def get_by_name(self, name: MessageType) -> Input:
        return self.by_name[name]

    def __str__(self):
        return f"Inputs({self._inputs})"

    def __repr__(self):
        return str(self)


__all__ = [
    "Inputs",
]
