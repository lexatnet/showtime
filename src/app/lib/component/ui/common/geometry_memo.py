"""GeometryMemo: помнить геометрию диалога между показами (in-memory)."""

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QByteArray

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QDialog, QWidget


class GeometryMemo:
    """Хранит saveGeometry/restoreGeometry одного диалога в памяти процесса.

    Владелец держит свой экземпляр; между показами одного диалога
    положение и размер восстанавливаются, после закрытия — запоминаются.
    """

    def __init__(self) -> None:
        self._data: bytes | None = None

    def restore(self, dialog: QWidget) -> None:
        """Восстановить геометрию диалога, если она уже запомнена."""
        if self._data is not None:
            dialog.restoreGeometry(QByteArray(self._data))

    def remember(self, dialog: QWidget) -> None:
        """Запомнить текущую геометрию диалога (если ещё жив)."""
        try:
            self._data = bytes(dialog.saveGeometry().data())
        except RuntimeError:  # объект уже уничтожен (тесты/сборка мусора)
            return


def run_dialog_with_geometry(dialog: QDialog, memo: GeometryMemo) -> int:
    """Показать диалог модально, восстановив и запомнив его геометрию."""
    memo.restore(dialog)
    code = dialog.exec()
    memo.remember(dialog)
    return code


__all__ = ["GeometryMemo", "run_dialog_with_geometry"]
