"""TagsController: диалоги тегов и оценки слайда, вынесенные из MainWindow."""

from contextlib import contextmanager
from logging import Logger, LoggerAdapter, getLogger
from typing import TYPE_CHECKING, Iterator

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QDialog, QInputDialog

from app.lib.dto.component.metadata.metadata import Metadata

from ..common.geometry_memo import GeometryMemo, run_dialog_with_geometry
from .tags.suggestions import TagsSuggestionsStore
from .tags.tags_input_dialog import TagsInputDialog

if TYPE_CHECKING:
    from .main_window import MainWindow


class TagsController:
    """Модальные диалоги редактирования метаданных слайда.

    Владеет подсказками тегов и геометрией диалогов; на время диалога
    ставит окно на паузу через переданный колбэк. Окно лишь делегирует
    сюда show_tags_dialog() и vote_slide().

    Гарантии:

    - одновременно открыт не более одного диалога контроллера: повторный
      вызов при открытом диалоге поднимает существующий, а не создаёт второй;
    - диалог относится к тому слайду, для которого открыт: при смене
      метаданных (переключили слайд) открытый диалог закрывается, а
      результат, пришедший после смены, не применяется.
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
        self._geometry = GeometryMemo()
        self._rate_geometry = GeometryMemo()
        #: открытый диалог контроллера и метаданные, к которым он относится
        self._active: tuple[QDialog, Metadata] | None = None
        window.signal_slide_metadata_changed.connect(self._on_slide_metadata_changed)

    def set_base_tags(self, tags: list[str]) -> None:
        """Задать базовые подсказки (все теги из хранилища метаданных).

        Недавние теги текущей сессии остаются впереди — их вес выше.
        """
        self._suggestions.set_base(tags)
        self._logger.info("base tag suggestions loaded: %d", len(tags))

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

    def _raise_active_dialog(self) -> None:
        """Поднять уже открытый диалог вместо создания второго."""
        if self._active is None:
            return
        dialog = self._active[0]
        self._logger.info("metadata dialog is already open — raising it")
        dialog.raise_()
        dialog.activateWindow()

    def _run_dialog(
        self, dialog: QDialog, metadata: Metadata, memo: GeometryMemo
    ) -> int:
        """Показать диалог как единственный активный и вернуть код выхода.

        Args:
            dialog: Модальный диалог контроллера.
            metadata: Метаданные, к которым диалог относится.
            memo: Хранилище геометрии этого диалога.

        Returns:
            Код QDialog (Accepted/Rejected).
        """
        # Окно могло уйти на другой слайд, пока создавали диалог: между
        # проверкой в show_tags_dialog() и этим местом события успевают
        # прокрутиться (restore геометрии, setFocus, toggle_pause). Тогда
        # сигнал смены метаданных приходит, когда _active ещё None, диалог
        # открывается для чужого слайда и висит до закрытия пользователем.
        if self._window.slide_metadata is not metadata:
            self._logger.info(
                "slide changed before metadata dialog opened — not showing"
            )
            return QDialog.DialogCode.Rejected
        self._active = (dialog, metadata)
        try:
            return run_dialog_with_geometry(dialog, memo)
        finally:
            self._active = None

    def _on_slide_metadata_changed(self, value: object) -> None:
        """Закрыть открытый диалог, если окно перешло на другие метаданные.

        Диалог открывался для конкретного слайда; после переключения он
        показывал бы чужие значения и записал бы их не туда — поэтому
        закрывается (как отмена).

        Args:
            value: Метаданные, которым окно соответствует теперь.
        """
        if self._active is None:
            return
        dialog, metadata = self._active
        if value is metadata:
            return
        self._logger.info("slide changed while metadata dialog is open — closing it")
        dialog.reject()

    def _is_current(self, metadata: Metadata) -> bool:
        """Метаданные всё ещё принадлежат текущему слайду окна?"""
        if self._window.slide_metadata is metadata:
            return True
        self._logger.warning(
            "slide changed while metadata dialog was open — result discarded"
        )
        return False

    def show_tags_dialog(self, metadata: Metadata) -> None:
        """Модально отредактировать теги слайда и сохранить результат.

        Args:
            metadata: Метаданные текущего слайда (уже не None — это
                проверяет окно перед делегированием).
        """
        if self._active is not None:
            self._raise_active_dialog()
            return
        with self.pause_on():
            tags_list = metadata.tags if metadata.tags else []

            dialog: TagsInputDialog = TagsInputDialog(
                title="slide tags",
                label_text="Add relevant tags:",
                tags_list=tags_list,
                suggestions=self._suggestions.suggestions,
                parent=self._window,
            )

            self._geometry.restore(dialog)
            dialog.tags_widget.line_edit.setFocus()
            if not self._is_current(metadata):
                return

            # exec() blocks code progression until the dialog frame closes
            code = self._run_dialog(dialog, metadata, self._geometry)
            if code == TagsInputDialog.DialogCode.Accepted and self._is_current(
                metadata
            ):
                selected_tags = dialog.get_selected_tags()
                new_tags = [i for i in selected_tags if i not in tags_list]
                self._suggestions.add(new_tags)
                metadata.tags = selected_tags
                self._window.push_slide_metadata(metadata)

    def vote_slide(self, metadata: Metadata) -> None:
        """Модально запросить оценку слайда и сохранить её в метаданных.

        Args:
            metadata: Метаданные текущего слайда (уже не None).
        """
        if self._active is not None:
            self._raise_active_dialog()
            return
        with self.pause_on():
            dialog = QInputDialog(self._window)
            dialog.setWindowTitle("slide rate")
            dialog.setLabelText("rate:")
            dialog.setInputMode(QInputDialog.InputMode.IntInput)
            dialog.setIntValue(int(metadata.rate or 0))

            self._rate_geometry.restore(dialog)
            if not self._is_current(metadata):
                return

            code = self._run_dialog(dialog, metadata, self._rate_geometry)
            if code == QDialog.DialogCode.Accepted and self._is_current(metadata):
                metadata.rate = dialog.intValue()
                self._window.push_slide_metadata(metadata)


__all__ = ["TagsController"]
