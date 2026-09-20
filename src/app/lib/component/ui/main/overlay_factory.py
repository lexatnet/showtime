"""Фабрика оверлея: построение Overlay с виджетами из конфига окна."""

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QWidget

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.component.ui.main.beat_info import BeatInfo
from app.lib.component.ui.main.bpm_info import BpmInfo
from app.lib.component.ui.main.display import Display
from app.lib.component.ui.main.form_panels import FORM_PANEL_TYPES, SlideMetadataForm
from app.lib.component.ui.main.overlay import Overlay
from app.lib.component.ui.main.slides_stream_info import SlidesStreamInfo
from app.lib.component.ui.main.spacer import Spacer
from app.lib.component.ui.main.waveform_info import WaveformInfo
from app.lib.dto.component.ui.main.config import (
    MainUIMainWindowOverlayConfig,
    MainUIWidgetType,
)


class OverlayFactory:
    """Собирает Overlay и его инфо-виджеты из конфигурации главного окна.

    Ссылки на созданные информационные виджеты сохраняются в переданный
    реестр (``widget_registry``), чтобы окно могло пробрасывать в них
    состояния потоков битов/слайдов.
    """

    def __init__(self, parent: QWidget) -> None:
        """Запомнить родителя для создаваемых виджетов; реестр пуст."""
        self._parent = parent
        self.widget_registry: dict[str, BaseLayoutWidget] = {}

    def create(
        self, config: MainUIMainWindowOverlayConfig, display: Display | None = None
    ) -> Overlay:
        """Построить оверлей с виджетами по конфигурации.

        Если в конфиге указана зона ``display_area`` и передан дисплей —
        его view встраивается в эту зону (L4, UC17); оверлей без общего
        эффекта прозрачности.
        """
        overlay = Overlay(
            self._parent,
            config=config.layout,
            apply_opacity=config.display_area is None,
        )

        for widget_config in config.widgets:
            widget = self._create_widget(widget_config.type)
            if widget is None:
                continue
            if widget_config.styles:
                configure_widget_palette(widget=widget, config=widget_config.styles)
            if widget_config.sizing:
                configure_widget_sizing(widget=widget, config=widget_config.sizing)
            overlay.addWidget(widget=widget, area_name=widget_config.area)

        if config.display_area and display is not None:
            overlay.addWidget(display.view, area_name=config.display_area)  # type: ignore[arg-type]  # noqa: E501

        return overlay

    def _create_widget(self, widget_type: MainUIWidgetType) -> BaseLayoutWidget | None:
        """Создать инфо-виджет по типу (каждый — максимум один)."""
        return self._get_or_create_widget(widget_type)

    def get_or_create_widget(
        self, widget_type: MainUIWidgetType
    ) -> BaseLayoutWidget | None:
        """Публичный доступ к фабрике виджетов (dock-панели переиспользуют).

        Виджет создаётся один раз и запоминается в реестре — тот же виджет
        нельзя поместить и в оверлей, и в dock-панель (кросс-валидация
        конфига запрещает дубли, а реестр делает это физически невозможным).
        """
        return self._get_or_create_widget(widget_type)

    def _get_or_create_widget(
        self, widget_type: MainUIWidgetType
    ) -> BaseLayoutWidget | None:
        """Создать инфо-виджет по типу (каждый — максимум один)."""
        key = widget_type.value
        if key in self.widget_registry:
            return self.widget_registry[key]

        widget: BaseLayoutWidget | None = None
        if widget_type == MainUIWidgetType.SPACER:
            widget = Spacer(self._parent)
        elif widget_type == MainUIWidgetType.BEAT_INFO:
            widget = BeatInfo(self._parent)
        elif widget_type == MainUIWidgetType.BPM_INFO:
            widget = BpmInfo(self._parent)
        elif widget_type == MainUIWidgetType.SLIDES_STREAM_INFO:
            widget = SlidesStreamInfo(self._parent)
        elif widget_type == MainUIWidgetType.WAVEFORM_INFO:
            widget = WaveformInfo(self._parent)
        elif widget_type == MainUIWidgetType.SLIDE_METADATA_FORM:
            widget = SlideMetadataForm(self._parent)

        if widget is not None:
            self.widget_registry[key] = widget
        return widget


def configure_widget_palette(widget: QWidget, config) -> None:
    """Применить цвет фона из конфига стилей к виджету."""
    # pylint: disable-next=no-name-in-module
    from PySide6.QtGui import QColor, QPalette

    palette = widget.palette()
    updated = False
    if config.background:
        updated = True
        color = QColor.fromString(config.background)
        palette.setColor(QPalette.ColorRole.Window, color)
        widget.setAutoFillBackground(True)

    if updated:
        widget.setPalette(palette)


def configure_widget_sizing(widget: QWidget, config) -> None:
    """Применить политики размера из конфига к виджету."""
    policy = widget.sizePolicy()
    updated = False
    if config.horizontal:
        policy.setHorizontalPolicy(config.horizontal.to_qt_sizing_policy())
        updated = True

    if config.vertical:
        policy.setVerticalPolicy(config.vertical.to_qt_sizing_policy())
        updated = True

    if updated:
        widget.setSizePolicy(policy)


__all__ = ["OverlayFactory"]
