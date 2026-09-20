"""Диалог редактирования hook-скрипта (этап 4 плана «Редактор hook-скриптов»).

Значение hooks — строка: путь к .py-файлу ИЛИ inline-текст; различие — по
суффиксу «.py», как в Script.__init__ (expressions/__init__.py). Диалог
позволяет переключить режим: inline — редактор с подсветкой, автодополнением
и live-валидацией (accept блокируется при ошибке); файл — путь + «Загрузить
в редактор» (просмотр/валидация содержимого; запись файла — вне диалога).
"""

import os
from pathlib import Path

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from app.lib.i18n import _

from .script_editor import ScriptEditorWidget


def looks_like_script_file(value: str) -> bool:
    """Значение hooks — путь к .py (суффиксное правило Script.__init__)."""
    return Path(value).suffix == ".py"


class ScriptEditDialog(QDialog):
    """Редактирование одного hook-значения: файл .py или inline-скрипт."""

    def __init__(
        self,
        hook_name: str,
        value: str = "",
        context_names: list[str] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(_("Script: {}").format(hook_name))
        self._file_mode = looks_like_script_file(value or "")

        layout = QVBoxLayout(self)

        mode_row = QHBoxLayout()
        self._inline_radio = QRadioButton(_("Inline script"))
        self._file_radio = QRadioButton(_(".py file"))
        (self._file_radio if self._file_mode else self._inline_radio).setChecked(True)
        self._inline_radio.toggled.connect(self._on_mode_change)
        mode_row.addWidget(self._inline_radio)
        mode_row.addWidget(self._file_radio)
        mode_row.addStretch()
        layout.addLayout(mode_row)

        # inline: редактор
        self._editor = ScriptEditorWidget(context_names=context_names)
        self._status_label = QLabel()
        self._editor.set_status_callback(
            lambda err: self._status_label.setText(err or "")
        )
        layout.addWidget(self._editor, stretch=1)

        # file: путь + выбор
        file_row = QHBoxLayout()
        file_row.addWidget(QLabel(_("Path:")))
        self._path_edit = QLineEdit(value if self._file_mode else "")
        file_row.addWidget(self._path_edit, stretch=1)
        browse = QPushButton("…")
        browse.clicked.connect(self._browse)
        file_row.addWidget(browse)
        load_btn = QPushButton(_("Load into editor"))
        load_btn.clicked.connect(self._load_file)
        file_row.addWidget(load_btn)
        layout.addLayout(file_row)
        layout.addWidget(self._status_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(640, 480)

        self._editor.setPlainText("" if self._file_mode else (value or ""))
        self._on_mode_change()

    # ------------------------------------------------------------------

    def _on_mode_change(self) -> None:
        inline = self._inline_radio.isChecked()
        self._editor.setEnabled(inline)
        self._path_edit.setEnabled(not inline)
        if inline:
            self._editor.validate_now()
        else:
            self._status_label.clear()

    def _browse(self) -> None:
        path, _unused = QFileDialog.getOpenFileName(
            self, _("Script"), "", "Python (*.py);;All files (*)"
        )
        if path:
            self._path_edit.setText(path)
            # выбранный с диска файл — это значение hooks: режим «файл»,
            # иначе inline-режим собрал бы свой текст вместо пути
            self._file_radio.setChecked(True)

    def _load_file(self) -> None:
        path = self._path_edit.text().strip()
        if not path or not os.path.exists(path):
            self._status_label.setText(_("File not found: {}").format(path))
            return
        with open(path, encoding="utf-8") as handle:
            self._editor.setPlainText(handle.read())
        self._editor.validate_now()

    def _accept(self) -> None:
        if self._inline_radio.isChecked():
            self._editor.validate_now()
            error = self._editor.validation_error()
            if error is not None:
                self._status_label.setText(error)
                return
        self.accept()

    def collect(self) -> str:
        """Итоговое значение hooks: inline-текст или путь к файлу.

        Невалидный inline-скрипт не возвращается никогда (пустая строка) —
        hooks хранит только валидные значения, accept при ошибке заблокирован.
        """
        if self._inline_radio.isChecked():
            if self._editor.validation_error() is not None:
                return ""
            return self._editor.toPlainText().strip()
        return self._path_edit.text().strip()


__all__ = [
    "ScriptEditDialog",
    "looks_like_script_file",
]
