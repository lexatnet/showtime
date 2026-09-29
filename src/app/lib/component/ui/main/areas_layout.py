import logging
from typing import Any, cast

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.dto.component.ui.main.config import (
    MainUIAlignment,
    MainUIGridLayoutConfig,
    MainUIHBoxLayoutConfig,
    MainUILayoutConfig,
    MainUIVBoxLayoutConfig,
)

logger = logging.getLogger(__name__)


class AreasLayout(BaseLayoutWidget):
    def __init__(self, *args, config: MainUILayoutConfig, **kwargs) -> None:
        logger.info("init AreasLayout")
        super().__init__(*args, **kwargs)
        self.debug = config.debug
        self.areas: dict[str, AreasLayout] = dict()
        self.config: MainUILayoutConfig = config

        # self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        # self.setStyleSheet("border: 2px solid blue; padding: 5px;")

        self._layout = self.create_layout(config=config)
        if self._layout:
            self.setLayout(self._layout)

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def create_vertical_box_layout(self, config: MainUIVBoxLayoutConfig) -> QVBoxLayout:
        layout = QVBoxLayout()
        logger.info("QVBoxLayout")

        if config.alignment:
            layout.setAlignment(MainUIAlignment.merge_qt_flags(config.alignment))
        if config.direction:
            layout.setDirection(config.direction.to_q_box_layout_direction())
        if config.areas:
            for area_config in config.areas:
                layout_config = cast(
                    MainUILayoutConfig,
                    (
                        area_config.layout
                        if area_config.layout is not None
                        else MainUIVBoxLayoutConfig()
                    ),
                )
                layout_config.debug = self.config.debug
                widget = AreasLayout(self, config=layout_config)
                if area_config.name:
                    self.areas[area_config.name] = widget
                    widget.setObjectName(area_config.name)
                self.areas.update(widget.areas)
                layout.addWidget(widget)

        return layout

    def create_horizontal_box_layout(
        self, config: MainUIHBoxLayoutConfig
    ) -> QHBoxLayout:
        layout = QHBoxLayout()
        logger.info("QHBoxLayout")

        if config.alignment:
            layout.setAlignment(MainUIAlignment.merge_qt_flags(config.alignment))
        if config.direction:
            layout.setDirection(config.direction.to_q_box_layout_direction())

        if config.areas:
            for area_config in config.areas:
                layout_config = cast(
                    MainUILayoutConfig,
                    (
                        area_config.layout
                        if area_config.layout is not None
                        else MainUIVBoxLayoutConfig()
                    ),
                )
                layout_config.debug = self.config.debug
                widget = AreasLayout(self, config=layout_config)
                if area_config.name:
                    self.areas[area_config.name] = widget
                    widget.setObjectName(area_config.name)
                self.areas.update(widget.areas)
                layout.addWidget(widget)

        return layout

    def create_grid_layout(self, config: MainUIGridLayoutConfig) -> QGridLayout:
        layout = QGridLayout()
        logger.info("QGridLayout")
        if config.rows:
            for index, row_config in enumerate(config.rows):
                if row_config is None:
                    continue
                row = index
                if row_config.row:
                    row = row_config.row
                if row_config.stretch_factor:
                    layout.setRowStretch(row, row_config.stretch_factor)
        if config.columns:
            for index, column_config in enumerate(config.columns):
                if column_config is None:
                    continue
                row = index
                if column_config.column:
                    row = column_config.column
                if column_config.stretch_factor:
                    layout.setColumnStretch(row, column_config.stretch_factor)
        if config.areas:
            for area_config in config.areas:
                layout_config = cast(
                    MainUILayoutConfig,
                    (
                        area_config.layout
                        if area_config.layout is not None
                        else MainUIVBoxLayoutConfig()
                    ),
                )
                layout_config.debug = self.config.debug
                widget = AreasLayout(self, config=layout_config)
                if area_config.name:
                    self.areas[area_config.name] = widget
                    widget.setObjectName(area_config.name)
                self.areas.update(widget.areas)
                layout.addWidget(widget, area_config.row, area_config.column)

        return layout

    def create_layout(
        self, config: MainUILayoutConfig
    ) -> QVBoxLayout | QHBoxLayout | QGridLayout:
        logger.info("create_layout %s", config)
        if isinstance(config, MainUIVBoxLayoutConfig):
            return self.create_vertical_box_layout(config=config)
        elif isinstance(config, MainUIHBoxLayoutConfig):
            return self.create_horizontal_box_layout(config=config)
        else:
            return self.create_grid_layout(config=config)

    def _addWidget(self, widget: QWidget):
        if isinstance(self._layout, QVBoxLayout):
            self._addWidgetToVerticalBoxLayout(widget)
        elif isinstance(self._layout, QHBoxLayout):
            self._addWidgetToHorizontalBoxLayout(widget)
        else:
            raise RuntimeError("Cant add widget to layout")

    def _addWidgetToHorizontalBoxLayout(self, widget: QWidget):
        kwargs: dict[str, Any] = {}
        config = cast(MainUIHBoxLayoutConfig, self.config)
        if config.nested:
            if config.nested.alignment:
                kwargs["alignment"] = MainUIAlignment.merge_qt_flags(
                    config.nested.alignment
                )

        self._layout.addWidget(widget, **kwargs)

    def _addWidgetToVerticalBoxLayout(self, widget: QWidget):
        kwargs: dict[str, Any] = {}
        config = cast(MainUIVBoxLayoutConfig, self.config)
        if config.nested:
            if config.nested.alignment:
                kwargs["alignment"] = MainUIAlignment.merge_qt_flags(
                    config.nested.alignment
                )
        self._layout.addWidget(widget, **kwargs)

    def addWidget(self, widget: BaseLayoutWidget, area_name: str):
        area = self.areas.get(area_name)
        if area:
            if self.config.debug:
                widget.debug = True
            # намеренно: AreasLayout._addWidget — внутренний API с check
            # на двойное добавление, публичный addWidget() их не делает
            area._addWidget(widget=widget)  # pylint: disable=protected-access
