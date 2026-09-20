"""Form-панели (этап A6): формы в dock-панелях, оверлее и модально.

Место показа формы:
- запись в ``main_window.docks.widgets`` (type из реестра форм) —
  форма живёт в dock-панели;
- иначе запись в ``overlay.widgets`` — форма в секции оверлея;
- иначе модальный вызов (существующие show_tags_dialog/vote_slide).

Реестр форм :data:`FORM_PANEL_TYPES` расширяется при появлении новой
формы; каждая форма — виджет :class:`BaseLayoutWidget`, получающий
метаданные слайда и эмитящий их сохранение через callback окна.
"""

from fractions import Fraction
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QPushButton, QVBoxLayout

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.i18n import _
from app.ui import tokens as design_tokens

if TYPE_CHECKING:
    from .main_window import MainWindow


class SlideMetadataForm(BaseLayoutWidget):
    """Форма метаданных текущего слайда: теги (строкой) и оценка.

    Незаполненный тег/оценка не меняют соответствующее поле. Сохранение
    через :meth:`set_save_callback` (окно подключает push_slide_metadata).
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._metadata: Optional[Metadata] = None
        self._save_callback: Optional[Callable[[Metadata], None]] = None
        self._init_ui()
        self._apply_styles()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        self._tags_edit = QComboBox(self)
        self._tags_edit.setEditable(True)
        layout.addWidget(self._tags_edit)

        self._rate_combo = QComboBox(self)
        self._rate_combo.addItem("—", None)
        for rate in range(1, 11):
            self._rate_combo.addItem(str(rate), rate)
        layout.addWidget(self._rate_combo)

        buttons = QHBoxLayout()
        apply_button = QPushButton(_("Save"), self)
        apply_button.clicked.connect(self._on_apply)
        buttons.addWidget(apply_button)
        layout.addLayout(buttons)

    def _apply_styles(self) -> None:
        self.setAutoFillBackground(True)
        palette = self.palette()
        palette.setColor(
            # pylint: disable-next=no-member
            palette.ColorRole.Window,
            # pylint: disable-next=no-member
            palette.color(palette.ColorRole.Window),
        )
        self.setPalette(palette)

    def set_save_callback(self, callback: Callable[[Metadata], None]) -> None:
        """Колбэк сохранения (окно подключает push_slide_metadata)."""
        self._save_callback = callback

    def on_slide_metadata(self, metadata: Optional[Metadata]) -> None:
        """Отразить метаданные текущего слайда (None — очистить форму)."""
        self._metadata = metadata
        if metadata is None:
            self._tags_edit.setEditText("")
            self._rate_combo.setCurrentIndex(0)
            return
        self._tags_edit.setEditText(" ".join(metadata.tags or []))
        rate = metadata.rate
        index = self._rate_combo.findData(rate) if rate is not None else 0
        self._rate_combo.setCurrentIndex(index if index >= 0 else 0)

    def _on_apply(self) -> None:
        """Применить: правка метаданных + сохранение через колбэк."""
        if self._metadata is None or self._save_callback is None:
            return
        tags_text = self._tags_edit.currentText().strip()
        if tags_text:
            self._metadata.tags = [
                tag for tag in tags_text.replace(",", " ").split() if tag
            ]
        rate = self._rate_combo.currentData()
        if rate is not None:
            self._metadata.rate = int(rate)
        self._save_callback(self._metadata)


#: Реестр форм: type.value -> фабрика виджета (расширяется новой формой).
FORM_PANEL_TYPES: Dict[str, Callable[[Any], BaseLayoutWidget]] = {
    "slide_metadata_form": lambda parent: SlideMetadataForm(parent),
}

#: Заголовки форм (msgid, перевод через _(); для dock-панелей и меню).
FORM_TITLES: Dict[str, str] = {
    "slide_metadata_form": "Slide metadata",
}


__all__ = ["FORM_PANEL_TYPES", "FORM_TITLES", "SlideMetadataForm"]
