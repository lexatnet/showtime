"""FullscreenController: полноэкранный режим окна, вынесенный из MainWindow."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .main_window import MainWindow


class FullscreenController:
    """Управляет переключением полноэкранного режима главного окна.

    Хранит флаг состояния и вызывает showFullScreen()/showMaximized()
    у окна. Окно сохраняет методы-делегаты enter/exit/toggle_fullscreen()
    и cancel_action() — на них ссылается белый список шорткатов.
    """

    def __init__(self, window: "MainWindow") -> None:
        """Запомнить окно и считать его развёрнутым (не fullscreen).

        Args:
            window: Главное окно.
        """
        self._window: "MainWindow" = window
        self.is_fullscreen = False

    def enter_fullscreen(self) -> None:
        """Развернуть окно на весь экран."""
        self._window.showFullScreen()
        self.is_fullscreen = True

    def exit_fullscreen(self) -> None:
        """Вернуть окно в развёрнутый (maximized) режим."""
        self._window.showMaximized()
        self.is_fullscreen = False

    def toggle_fullscreen(self) -> None:
        """Переключить полноэкранный режим."""
        if self.is_fullscreen:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()


__all__ = ["FullscreenController"]
