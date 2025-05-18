from app.beat.tick_receptor import TickReceptor


class TickBus(TickReceptor):
    def __init__(self, receptors: list[TickReceptor]):
        self._receptors = receptors

    def recept_tick(self, tick):
        for receptor in self._receptors:
            receptor.recept_tick(tick)
