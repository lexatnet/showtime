"""TagsController: диалоги тегов и оценки слайда, вынесенные из MainWindow."""

from contextlib import contextmanager
from logging import Logger, LoggerAdapter, getLogger
from typing import TYPE_CHECKING, Iterator

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QInputDialog

from app.lib.dto.component.metadata.metadata import Metadata

from .tags.suggestions import TagsSuggestionsStore
from .tags.tags_input_dialog import TagsInputDialog

if TYPE_CHECKING:
    from .main_window import MainWindow


class TagsController:
    """Модальные диалоги редактирования метаданных слайда.

    Владеет подсказками тегов и геометрией диалога; на время диалога
    ставит окно на паузу через переданный колбэк. Окно лишь делегирует
    сюда show_tags_dialog() и vote_slide().
    """

    def __init__(
        self,
        window: "MainWindow",
        logger: Logger | LoggerAdapter = getLogger(__name__),
    ) -> None:
        """Запомнить окно-родитель диалогов.

        Args:
            window: Главное окно (родитель диалогов и источник паузы).
            logger: Логгер компонента.
        """
        self._window: "MainWindow" = window
        self._logger = logger
        self._suggestions = TagsSuggestionsStore()
        self._saved_dialog_geometry: bytes | None = None

    @property
    def suggestions(self) -> list[str]:
        """Текущие подсказки тегов."""
        return self._suggestions.suggestions

    @contextmanager
    def pause_on(self) -> Iterator[bool]:
        """Поставить окно на паузу на время диалога (см. MainWindow.pause_on)."""
        was_paused = False
        if not self._window.is_paused:
            was_paused = True
            self._window.toggle_pause()
        try:
            yield was_paused
        finally:
            if was_paused:
                self._window.toggle_pause()

    def show_tags_dialog(self, metadata: Metadata) -> None:
        """Модально отредактировать теги слайда и сохранить результат.

        Args:
            metadata: Метаданные текущего слайда (уже не None — это
                проверяет окно перед делегированием).
        """
        with self.pause_on():
            tags_list = metadata.tags if metadata.tags else []

            dialog: TagsInputDialog = TagsInputDialog(
                title="slide tags",
                label_text="Add relevant tags:",
                tags_list=tags_list,
                suggestions=self._suggestions.suggestions,
                parent=self._window,
            )

            # Restore the position/size from the previous call if it exists
            if self._saved_dialog_geometry is not None:
                dialog.restoreGeometry(self._saved_dialog_geometry)

            dialog.tags_widget.line_edit.setFocus()

            # exec() blocks code progression until the dialog frame closes
            if dialog.exec() == TagsInputDialog.DialogCode.Accepted:
                selected_tags = dialog.get_selected_tags()
                new_tags = [i for i in selected_tags if i not in tags_list]
                self._suggestions.add(new_tags)
                metadata.tags = selected_tags
                self._window.push_slide_metadata(metadata)

            # Extract and save the final window layout before it is garbage
            # collected; convert to bytes via bytes() since QByteArray can
            # clear out of-scope data.
            self._saved_dialog_geometry = bytes(dialog.saveGeometry().data())

    def vote_slide(self, metadata: Metadata) -> None:
        """Модально запросить оценку слайда и сохранить её в метаданных.

        Args:
            metadata: Метаданные текущего слайда (уже не None).
        """
        with self.pause_on():
            val, ok = QInputDialog.getInt(
                self._window,
                "slide rate",
                "rate:",
                value=metadata.rate,
            )
            if ok:
                metadata.rate = val
                self._window.push_slide_metadata(metadata)


__all__ = ["TagsController"]
