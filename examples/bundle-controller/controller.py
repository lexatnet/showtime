"""Пример контроллера: на каждом бите показывает следующий слайд.

Контроллер — единственный источник выбора в этом конфиге (без ``queue`` и
selection-хуков). Экземпляр создаётся с фасадом ``api``; методы-события
объявляются как ``on_<событие>(self, api, ...)``, отсутствующий метод —
no-op. Состояние контроллера — его собственный словарь: рантайм не даёт
общего хранилища.

Своих потоков и таймеров контроллер не запускает: показ идёт в потоке
компонента, фоновые задачи — отдельный сервис приложения.
"""


class Controller:
    def __init__(self, api):
        self.api = api
        self.shows = 0

    def on_start(self, api):
        api.log("controller started, library: " + str(len(api.library())))

    def on_beat(self, api, beat):
        """Бит: следующий слайд библиотеки и показ с триггером бита."""
        api.next()
        self.shows += 1
        # кандидат следующего показа: сосед текущего слайда
        current = api.current()
        if current is not None:
            api.predict([current])
        api.show()

    def on_manual(self, api, record):
        """Ручной NEXT/PREV: ручной показ уже сделал компонент."""
        api.log({"manual": record.path, "trigger": record.trigger, "shows": self.shows})

    def on_slide_shown(self, api, record):
        if record.trigger == "beat":
            api.log("beat show #" + str(self.shows) + ": " + record.path)

    def on_metadata_loaded(self, api):
        api.log("metadata loaded for " + str(len(api.metadata())) + " slides")

    def on_stop(self, api):
        api.log("controller stopped after " + str(self.shows) + " shows")
