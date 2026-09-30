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

from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
)

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.component.ui.main.tags.autocomplete_tags import AutoCompleteTagsWidget
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.i18n import _

if TYPE_CHECKING:
    from .main_window import MainWindow


class SlideMetadataForm(BaseLayoutWidget):
    """Форма метаданных текущего слайда: теги (капсулы) и оценка.

    Теги редактируются тем же виджетом, что и в диалоге тегирования
    (:class:`AutoCompleteTagsWidget`): капсулы с автодополнением по
    подсказкам (недавние + базовые из хранилища метаданных). Незаполненная
    оценка не меняет поле; теги сохраняются как показано в форме.
    Сохранение через :meth:`set_save_callback` (окно подключает
    push_slide_metadata).
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._metadata: Optional[Metadata] = None
        self._save_callback: Optional[Callable[[Metadata], None]] = None
        self._suggestions_provider: Optional[Callable[[], List[str]]] = None
        self._init_ui()
        self._apply_styles()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        self._tags_widget = AutoCompleteTagsWidget(parent=self)
        layout.addWidget(self._tags_widget)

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

    def set_suggestions_provider(
        self, provider: Callable[[], List[str]] | None
    ) -> None:
        """Поставщик подсказок тегов (окно отдаёт TagsController.suggestions)."""
        self._suggestions_provider = provider

    def _refresh_suggestions(self) -> None:
        """Обновить подсказки автодополнения (свежие на момент вызова)."""
        if self._suggestions_provider is not None:
            self._tags_widget.suggestions = list(self._suggestions_provider())
            self._tags_widget.update_completer()

    def on_slide_metadata(self, metadata: Optional[Metadata]) -> None:
        """Отразить метаданные текущего слайда (None — очистить форму)."""
        self._metadata = metadata
        self._refresh_suggestions()
        if metadata is None:
            self._tags_widget.set_tags([])
            self._rate_combo.setCurrentIndex(0)
            return
        self._tags_widget.set_tags(metadata.tags or [])
        rate = metadata.rate
        index = self._rate_combo.findData(rate) if rate is not None else 0
        self._rate_combo.setCurrentIndex(index if index >= 0 else 0)

    def _on_apply(self) -> None:
        """Применить: правка метаданных + сохранение через колбэк."""
        if self._metadata is None or self._save_callback is None:
            return
        self._metadata.tags = list(self._tags_widget.get_tags())
        rate = self._rate_combo.currentData()
        if rate is not None:
            self._metadata.rate = int(rate)
        self._save_callback(self._metadata)


#: Реестр форм: type.value -> фабрика виджета (расширяется новой формой).
FORM_PANEL_TYPES: Dict[str, Callable[[Any], BaseLayoutWidget]] = {
    "slide_metadata_form": SlideMetadataForm,
}

#: Заголовки форм (msgid, перевод через _(); для dock-панелей и меню).
FORM_TITLES: Dict[str, str] = {
    "slide_metadata_form": "Slide metadata",
}


__all__ = ["FORM_PANEL_TYPES", "FORM_TITLES", "SlideMetadataForm"]
