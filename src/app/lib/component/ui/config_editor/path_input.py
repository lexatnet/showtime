"""Поле ввода пути с выбором с диска (этап C1).

PathInput — QLineEdit с кнопкой «…»: клик открывает QFileDialog
(режим dir — выбор папки, file — выбор файла с фильтром имён) и
записывает выбор в line edit. Существование пути НЕ проверяется:
рантайм валидирует сам, путь может указывать на ещё не созданный файл.

Контракт text()/setText() совпадает с QLineEdit — сборщик форм
(component_form._make_editor, будущий сборщик док-панели B2) работает
с PathInput тем же кодом, что и с обычным текстовым полем.
"""

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QWidget,
)

from app.lib.i18n import _

PATH_MODE_DIR = "dir"
PATH_MODE_FILE = "file"


class PathInput(QWidget):
    """Ввод пути с кнопкой выбора с диска (dir или file)."""

    def __init__(
        self,
        value: str = "",
        mode: str = PATH_MODE_FILE,
        name_filter: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if mode not in (PATH_MODE_DIR, PATH_MODE_FILE):
            raise ValueError(f"unknown path mode: {mode!r}")
        self._mode = mode
        self._name_filter = name_filter

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._edit = QLineEdit(value)
        layout.addWidget(self._edit)
        button = QPushButton("…")
        button.setToolTip(_("Choose from disk"))
        button.clicked.connect(self._browse)
        layout.addWidget(button)

    def text(self) -> str:
        """Текущее значение пути."""
        return self._edit.text()

    def setText(self, value: str) -> None:  # noqa: N802 (QLineEdit-контракт)
        """Установить значение пути."""
        self._edit.setText(value)

    def _browse(self) -> None:
        if self._mode == PATH_MODE_DIR:
            selected = QFileDialog.getExistingDirectory(
                self, _("Choose a folder"), self._edit.text()
            )
        else:
            selected, _unused = QFileDialog.getOpenFileName(
                self, _("Choose a file"), self._edit.text(), self._name_filter
            )
        if selected:
            self._edit.setText(selected)


__all__ = ["PATH_MODE_DIR", "PATH_MODE_FILE", "PathInput"]
