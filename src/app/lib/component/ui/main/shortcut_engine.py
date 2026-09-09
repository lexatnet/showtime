"""Движок горячих клавиш главного окна: шорткаты из конфига + скрипты."""

import logging
from itertools import accumulate
from pprint import pformat
from typing import Any, Callable

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QKeySequence, QShortcut

from app.lib.dto.component.ui.main.config import (
    MainUIMainWindowConfig,
    MainUIMainWindowShortcutConfig,
)
from app.lib.expressions import Script

logger = logging.getLogger(__name__)


def get_tree_levels(tree_string: str, delimiter: str = ".") -> list[str]:
    """Строит прогрессивную иерархию путей из строки с разделителем.

    Функция разбивает строку классификационного дерева по разделителю
    и накапливает части, формируя путь каждого уровня от корня до листа.

    Args:
        tree_string: Строка иерархического пути
          (например, "animal.mammal.canine.dog").
        delimiter: Разделитель уровней иерархии. По умолчанию ".".

    Returns:
        Список строк, где каждый элемент — всё более глубокий
        уровень иерархии.

    Examples:
        >>> get_tree_levels("animal.mammal.canine")
        ['animal', 'animal.mammal', 'animal.mammal.canine']

        >>> get_tree_levels("hardware/cpu/intel", delimiter="/")
        ['hardware', 'hardware/cpu', 'hardware/cpu/intel']
    """
    return list(
        accumulate(tree_string.split(delimiter), lambda a, b: f"{a}{delimiter}{b}")
    )


class ShortcutEngine:
    """Создаёт QShortcut из конфигурации и исполняет их действия.

    Действие шортката — либо метод окна по имени, либо пользовательский
    скрипт, исполняемый в контексте окна (см. ``script_context``).
    """

    def __init__(
        self,
        window,  # MainWindow (утинная типизация: hasattr + script_context)
        parent,  # QWidget-родитель для QShortcut
        config: MainUIMainWindowConfig | None,
    ) -> None:
        """Запомнить окно (источник методов и контекста скриптов)."""
        self._window = window
        self._parent = parent
        self._config = config

    def create_shortcuts(self) -> None:
        """Создать QShortcut для каждой записи в конфиге шорткатов."""
        if not self._config:
            return

        standard_keys_map: dict[str, QKeySequence.StandardKey] = {
            "StandardKey.Cancel": QKeySequence.StandardKey.Cancel,
            "StandardKey.MoveToNextChar": QKeySequence.StandardKey.MoveToNextChar,
            "StandardKey.MoveToPreviousChar": (
                QKeySequence.StandardKey.MoveToPreviousChar
            ),
        }

        for shortcut in self._config.shortcuts:
            trigger: str | QKeySequence.StandardKey = standard_keys_map.get(
                shortcut.trigger, shortcut.trigger
            )
            sequence = QKeySequence(trigger)
            binding = QShortcut(sequence, self._parent)
            callback = self._callback(shortcut=shortcut)
            if callback:
                binding.activated.connect(callback)

    def _callback(
        self, shortcut: MainUIMainWindowShortcutConfig
    ) -> Callable[[], None] | None:
        """Выбрать callback для шортката: метод по имени либо скрипт.

        Args:
            shortcut: Конфигурация одного шортката.

        Returns:
            Callable без аргументов либо None, если действие не задано.
        """
        if shortcut.action and hasattr(self._window, shortcut.action):
            return getattr(self._window, shortcut.action)
        if shortcut.script:
            script = Script(shortcut.script)
            return lambda: script.exec(context=self.script_context())
        return None

    def script_context(self) -> dict[str, Any]:
        """Собрать контекст выполнения пользовательских скриптов шорткатов."""
        window = self._window
        return {
            "log": lambda data: window.logger.info(pformat(data)),
            "display_next_slide": window.display_next_slide,
            "display_previous_slide": window.display_previous_slide,
            "reset_beat_progress": window.reset_beat_progress,
            "reset_pattern_progress": window.reset_pattern_progress,
            "next_beat": window.next_beat,
            "prev_beat": window.prev_beat,
            "next_pattern": window.next_pattern,
            "prev_pattern": window.prev_pattern,
            "get_status": lambda: window.status.value,
        }


__all__ = ["ShortcutEngine", "get_tree_levels"]
