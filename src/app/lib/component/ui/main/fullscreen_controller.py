"""FullscreenController: полноэкранные режимы окна, вынесенные из MainWindow.

Два полноэкранных варианта (этап A2.5):
- «чистый показ» (clean): доки скрыты, виден дисплей + оверлей;
- «с панелями» (panels): доки видимы.

Механика: Qt НЕ скрывает QDockWidget при showFullScreen (проверено пробой
под xvfb 2026-09-16) — видимость доков переключается вручную по режиму.
"""

from enum import StrEnum, auto
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from .main_window import MainWindow


class FullscreenMode(StrEnum):
    """Вариант полноэкранного режима."""

    CLEAN = auto()
    PANELS = auto()


class FullscreenController:
    """Управляет полноэкранными режимами главного окна.

    Хранит текущий режим и список dock-панелей, скрытых при уходе в
    «чистый показ» (восстанавливаются при возврате). Окно сохраняет
    методы-делегаты enter/exit/toggle_fullscreen(), enter_fullscreen_clean(),
    enter_fullscreen_panels() и cancel_action() — на них ссылается белый
    список шорткатов.
    """

    def __init__(self, window: "MainWindow") -> None:
        """Запомнить окно и считать его развёрнутым (не fullscreen).

        Args:
            window: Главное окно.
        """
        self._window: "MainWindow" = window
        self.is_fullscreen = False
        self.mode: FullscreenMode | None = None
        self._hidden_docks: List[str] = []

    # --------------------------- служебные ---------------------------

    def _dock_factory_docks(self) -> dict:
        """Доки окна (dict type -> QDockWidget; пусто в legacy-режиме)."""
        return getattr(self._window, "docks", {}) or {}

    def _set_docks_visible(self, visible: bool) -> None:
        """Показать/скрыть все dock-панели окна."""
        for dock in self._dock_factory_docks().values():
            dock.setVisible(visible)

    def _hide_docks_for_clean(self) -> None:
        """Скрыть видимые доки, запомнив их набор для восстановления."""
        self._hidden_docks = [
            key for key, dock in self._dock_factory_docks().items() if dock.isVisible()
        ]
        self._set_docks_visible(False)

    def _restore_docks_after_clean(self) -> None:
        """Вернуть видимость докам, скрытым «чистым показом»."""
        docks = self._dock_factory_docks()
        for key in self._hidden_docks:
            dock = docks.get(key)
            if dock is not None:
                dock.setVisible(True)
        self._hidden_docks = []

    def _enter(self, mode: FullscreenMode) -> None:
        """Войти в полноэкранный режим заданного варианта."""
        if self.is_fullscreen and self.mode == mode:
            return
        if self.is_fullscreen and self.mode == FullscreenMode.CLEAN:
            # смена варианта из clean: вернуть спрятанные доки и меню
            self._restore_docks_after_clean()
            self._window.menuBar().show()
        if mode == FullscreenMode.CLEAN:
            self._hide_docks_for_clean()
            # Qt не скрывает menubar при showFullScreen — прячем вручную
            self._window.menuBar().hide()
        self.mode = mode
        self.is_fullscreen = True
        self._window.showFullScreen()

    # ---------------------------- публичное ----------------------------

    def enter_fullscreen_clean(self) -> None:
        """Полный экран в режиме «чистый показ»: дисплей + оверлей, доки скрыты."""
        self._enter(FullscreenMode.CLEAN)

    def enter_fullscreen_panels(self) -> None:
        """Полный экран в режиме «с панелями»: доки видимы."""
        self._enter(FullscreenMode.PANELS)

    def enter_fullscreen(self) -> None:
        """Полный экран с вариантом по умолчанию (docks.fullscreen_default)."""
        config = getattr(self._window, "config", None)
        default = FullscreenMode.CLEAN
        docks_config = getattr(config, "docks", None) if config else None
        if (
            docks_config is not None
            and docks_config.fullscreen_default.value == "panels"
        ):
            default = FullscreenMode.PANELS
        self._enter(default)

    def exit_fullscreen(self) -> None:
        """Вернуть окно в развёрнутый (maximized) режим."""
        if self.mode == FullscreenMode.CLEAN:
            self._restore_docks_after_clean()
            self._window.menuBar().show()
        self.mode = None
        self.is_fullscreen = False
        self._window.showMaximized()

    def toggle_fullscreen(self) -> None:
        """Переключить полноэкранный режим (вариант по умолчанию)."""
        if self.is_fullscreen:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()


__all__ = ["FullscreenController", "FullscreenMode"]
