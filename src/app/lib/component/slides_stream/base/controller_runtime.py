"""Рантайм доверенного контроллера ``slides_stream``.

Контроллер — Python-модуль в процессе и единственный источник выбора
слайда: схема конфига запрещает вместе с ним ``queue`` и selection-хуки
(``on_recept_beat``/``on_prediction``). Модуль загружается ``importlib``
только когда политика исполнения кода разрешает файловый код: согласие
при открытии, ``--allow-code`` или доверенное расположение. Отказ →
restricted: декларативная часть работает, модуль не импортируется.

События в порядке показа: ``start`` → ``beat`` (до выбора) → ``slide_shown``
(после эмиссии) → ``manual`` (ручной показ) → ``prediction``; отдельно
``metadata_loaded`` (после ответа метаданных) и ``stop`` (остановка).
Обработчик события — метод экземпляра ``on_<событие>(self, api, ...)``;
отсутствующий метод — no-op. Исключение обработчика логируется с
трассировкой, показ продолжается, счётчик сбоев растёт.

Модуль контроллера обязан объявить класс ``Controller``; экземпляр
создаётся один раз с фасадом :class:`ControllerAPI`. Своих потоков и
таймеров контроллер в v1 не запускает — это вне гарантий рантайма.

Модуль Qt-free: фасад работает с компонентом по его публичным свойствам,
поэтому рантайм проверяется без приложения.
"""

import hashlib
import importlib.util
import logging
import os
import sys
from pathlib import Path
from pprint import pformat
from typing import Any

from app.lib.code_policy import DEFAULT_CODE_POLICY, CodePolicy
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide

from .history import SHOW_HISTORY_LIMIT, ShowRecord

#: события рантайма в порядке канала показа (start/stop/metadata — отдельно)
EVENT_NAMES = (
    "start",
    "beat",
    "slide_shown",
    "manual",
    "prediction",
    "metadata_loaded",
    "stop",
)
#: имя класса, который обязан объявить модуль контроллера
CONTROLLER_CLASS_NAME = "Controller"


class ControllerLoadError(Exception):
    """Модуль контроллера не загружен: понятная причина без stack trace."""


class ControllerAPI:
    """Фасад контроллера: библиотека, курсор, показ, факты, метаданные.

    Фасад не даёт постоянного хранилища: состояние контроллера — его
    собственный словарь. Все чтения возвращают копии, чтобы контроллер не
    менял состояние компонента мимо методов фасада.
    """

    def __init__(self, component: Any, runtime: "ControllerRuntime"):
        self._component = component
        self._runtime = runtime

    # --- библиотека и курсор -------------------------------------------

    def library(self) -> list[Slide]:
        """Слайды библиотеки (копия списка)."""
        return list(self._component.playlist.slides)

    def current(self) -> Slide | None:
        """Текущий слайд или ``None``, пока список не получен."""
        return self._component.playlist.current

    def current_index(self) -> int:
        """Позиция текущего слайда в библиотеке."""
        return self._component.playlist.current_index

    def next(self) -> None:
        """Переставить курсор на следующий слайд (без показа)."""
        self._component.set_next_slide()

    def previous(self) -> None:
        """Переставить курсор на предыдущий слайд (без показа)."""
        self._component.set_previous_slide()

    def set_current(self, path: str) -> bool:
        """Сделать текущим слайд с путём ``path``; ``False`` — такого нет."""
        if not isinstance(path, str) or not path:
            return False
        for index, slide in enumerate(self._component.playlist.slides):
            if slide.path == path:
                self._component.set_current_slide(index)
                return True
        return False

    def show(self, trigger: str | None = None) -> None:
        """Показать текущий слайд.

        ``trigger`` — триггер истории (``beat``/``manual``/``init``); без
        него показ из обработчика ``beat`` считается битом, из любого
        другого места — первичным показом.
        """
        self._component.emit_current_slide(trigger)

    # --- предсказание ---------------------------------------------------

    def predict(self, slides: list[Slide]) -> None:
        """Передать кандидатов следующего показа (порядок = вероятность)."""
        self._runtime.add_prediction(slides)

    # --- факты о показах -------------------------------------------------

    def fact(self, name: str) -> int | None:
        """Read-only факт компонента или ``None`` для неизвестного имени."""
        if not isinstance(name, str):
            return None
        history = self._component.history
        if name == "shown_total":
            return history.shown_total
        if name == "history_length":
            return history.history_length
        if name == "library_index":
            return self._component.playlist.current_index
        if name == "library_count":
            return len(self._component.playlist.slides)
        return None

    def recent_shows(self, limit: int = SHOW_HISTORY_LIMIT) -> list[dict[str, Any]]:
        """Последние показы (старые → новые) копиями словарей."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            return []
        return [record.as_dict() for record in self._component.history.recent(limit)]

    # --- метаданные и лог ------------------------------------------------

    def metadata(self) -> dict[str, Metadata]:
        """Копия кэша метаданных «путь слайда → метаданные»."""
        return self._component.metadata_cache.mapping()

    def all_tags(self) -> list[str]:
        """Все теги библиотеки по алфавиту (копия)."""
        return self._component.metadata_index.all_tags()

    def slides_by_tag(self, tag: str) -> list[Slide]:
        """Слайды библиотеки с тегом ``tag`` (порядок библиотеки, копия)."""
        return self._component.metadata_index.slides_by_tag(tag)

    def slides_by_rate(self, rate: int) -> list[Slide]:
        """Слайды библиотеки с рейтингом ровно ``rate`` (0 — без оценки)."""
        return self._component.metadata_index.slides_by_rate(rate)

    def refresh_metadata(self) -> bool:
        """Перезапросить метаданные библиотеки; ``False`` — канала нет."""
        return self._component.refresh_metadata()

    def log(self, data: Any) -> None:
        """Записать данные в лог компонента."""
        self._runtime.log(pformat(data))


class ControllerRuntime:
    """Загруженный контроллер: фасад, счётчик сбоев и диспетчер событий."""

    def __init__(
        self,
        controller: Any | None,
        component: Any,
        logger: logging.LoggerAdapter,
        source: str,
    ) -> None:
        self.controller = controller
        self.logger = logger
        self.source = source
        self.failures = 0
        #: последняя ошибка обработчика (текст) — для диагностики
        self.last_error: str | None = None
        self._stopped = False
        self._prediction_collector = _PredictionCollector()
        self.api = ControllerAPI(component=component, runtime=self)

    def dispatch(self, event: str, *args: Any) -> None:
        """Вызвать обработчик события, если он объявлен.

        Args:
            event: имя события из :data:`EVENT_NAMES`.
            args: данные события после фасада.
        """
        handler = getattr(self.controller, f"on_{event}", None)
        if handler is None:
            return
        try:
            handler(self.api, *args)
        except Exception as error:  # pylint: disable=broad-exception-caught
            self.failures += 1
            self.last_error = f"{event}: {error}"
            self.logger.exception(
                "controller handler on_%s failed (%s, failures=%d)",
                event,
                self.source,
                self.failures,
            )

    def log(self, text: str) -> None:
        """Записать строку в лог компонента (для фасада ``log``)."""
        self.logger.info(text)

    def dispatch_stop(self) -> None:
        """Событие ``stop`` один раз (остановка приложения)."""
        if self._stopped:
            return
        self._stopped = True
        self.dispatch("stop")

    def add_prediction(self, slides: list[Slide]) -> None:
        """Добавить кандидатов, переданных контроллером через ``predict``."""
        self._prediction_collector.add(slides)

    def take_predictions(self) -> list[Slide]:
        """Отдать собранных кандидатов и начать новый сбор."""
        candidates = self._prediction_collector.candidates
        self._prediction_collector = _PredictionCollector()
        return candidates


class _PredictionCollector:
    """Копит кандидатов ``predict``: дедупликация по пути, порядок добавления."""

    def __init__(self) -> None:
        self._candidates: list[Slide] = []
        self._seen: set[str] = set()

    def add(self, slides: list[Slide]) -> None:
        for slide in slides:
            if slide.path not in self._seen:
                self._seen.add(slide.path)
                self._candidates.append(slide)

    @property
    def candidates(self) -> list[Slide]:
        return list(self._candidates)


def load_controller(
    definition: str,
    *,
    policy: CodePolicy | None,
    component: Any,
    logger: logging.LoggerAdapter,
) -> ControllerRuntime | None:
    """Загрузить контроллер из файла ``definition`` по политике кода.

    Args:
        definition: путь к ``.py``-модулю контроллера (абсолютный либо
            раскрытый загрузчиком пакета).
        policy: политика исполнения кода компонента; ``None`` — гейт не
            применялся, код считается разрешённым.
        component: компонент, которому принадлежит контроллер.
        logger: логгер компонента.

    Returns:
        Рантайм контроллера либо ``None``: политика не разрешает файловый
        код, модуль отсутствует или не объявляет ``Controller``. Ошибки
        логируются и не роняют показ — декларативная часть продолжает
        работать.
    """
    if not definition:
        return None
    effective = policy or DEFAULT_CODE_POLICY
    if not effective.allows_script(definition):
        logger.warning(
            "controller skipped by code policy (%s): %s", effective.reason, definition
        )
        return None
    try:
        controller_class = _import_controller_class(definition)
        runtime = ControllerRuntime(
            controller=None, component=component, logger=logger, source=definition
        )
        # pylint: disable-next=not-callable — класс проверен isinstance() в импорте
        runtime.controller = controller_class(runtime.api)
        logger.info("controller loaded: %s", definition)
        return runtime
    except ControllerLoadError as error:
        logger.error("controller not loaded: %s", error)
        return None
    except Exception as error:  # pylint: disable=broad-exception-caught
        logger.exception("controller failed to start: %s", error)
        return None


def _import_controller_class(definition: str) -> Any:
    """Импортировать модуль и достать из него класс ``Controller``."""
    path = Path(os.path.expanduser(definition))
    if not path.is_file():
        raise ControllerLoadError(f"controller file does not exist: {definition}")
    module_name = (
        "showtime_controller_"
        + hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:10]
    )
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ControllerLoadError(f"cannot load controller module: {definition}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as error:  # pylint: disable=broad-exception-caught
        sys.modules.pop(module_name, None)
        raise ControllerLoadError(f"controller import failed: {error}") from error
    controller_class = getattr(module, CONTROLLER_CLASS_NAME, None)
    if not isinstance(controller_class, type):
        raise ControllerLoadError(
            f"controller module does not define class {CONTROLLER_CLASS_NAME}: "
            f"{definition}"
        )
    return controller_class


__all__ = [
    "CONTROLLER_CLASS_NAME",
    "EVENT_NAMES",
    "ControllerAPI",
    "ControllerLoadError",
    "ControllerRuntime",
    "load_controller",
]
