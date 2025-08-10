from app.components.component_signal_name import ComponentSignalName
from app.components.component_slot import ComponentSlot


class ComponentSlots:
    def __init__(self, slots: list[ComponentSlot]):
        self._slots = slots
        self._slots_by_name = None

    def __iter__(self):
        return iter(self._slots)

    @property
    def slot_by_name(self):
        if self._slots_by_name is None:
            self._slots_by_name: dict[ComponentSignalName, ComponentSlot] = {}
            for slot in self._slots:
                self._slots_by_name[slot.name] = slot
        return self._slots_by_name

    def get_by_name(self, name: ComponentSignalName) -> ComponentSlot:
        return self.slot_by_name[name]

    def __str__(self):
        return f"ComponentSlots({self._slots})"

    def __repr__(self):
        return str(self)


__all__ = [
    "ComponentSlots",
]
