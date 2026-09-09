"""Движок горячих клавиш главного окна: шорткаты из конфига + скрипты.

Действие шортката из конфига — либо ``action`` (имя метода окна из
белого списка), либо ``script`` (пользовательский скрипт в ограниченном
контексте, см. :class:`ShortcutEngine.script_context`).
"""

import logging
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


class ShortcutEngine:
    """Создаёт QShortcut из конфигурации и исполняет их действия.

    Действие шортката — либо метод окна по имени (из белого списка
    ``ALLOWED_ACTIONS``), либо пользовательский скрипт, исполняемый в
    контексте окна (см. ``script_context``).
    """

    #: Методы окна, разрешённые в ``action`` шортката. getattr без
    #: списка биндил на окне всё, включая close() и deleteLater().
    ALLOWED_ACTIONS: frozenset[str] = frozenset(
        {
            "toggle_pause",
            "tap_tempo",
            "reset_tap_tempo",
            "display_next_slide",
            "display_previous_slide",
            "reset_beat_progress",
            "reset_pattern_progress",
            "next_beat",
            "prev_beat",
            "next_pattern",
            "prev_pattern",
            "toggle_fullscreen",
            "enter_fullscreen",
            "exit_fullscreen",
            "cancel_action",
            "show_tags_dialog",
            "vote_slide",
            "toggle_listen_hotkeys",
        }
    )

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
        if shortcut.action:
            if shortcut.action not in self.ALLOWED_ACTIONS:
                logger.warning(
                    "Shortcut action '%s' is not in the allowed list, skipped",
                    shortcut.action,
                )
            elif hasattr(self._window, shortcut.action):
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


__all__ = ["ShortcutEngine"]
