import logging
from typing import cast

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import Qt, Signal, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QFont, QPainter, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import (
    QBoxLayout,
    QGridLayout,
    QHBoxLayout,
    QLayout,
    QSizePolicy,
    QStyle,
    QStyleOption,
    QVBoxLayout,
    QWidget,
)

from app.lib.dto.component.ui.main.config import (
    MainUIGridLayoutConfig,
    MainUIHBoxLayoutConfig,
    MainUILayoutConfig,
    MainUIVBoxLayoutConfig,
    MainUIVDirection,
)

logger = logging.getLogger(__name__)


class AreasLayout(QWidget):
    def __init__(self, *args, config: MainUILayoutConfig, **kwargs) -> None:
        logger.info("init AreasLayout")
        super().__init__(*args, **kwargs)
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
            layout.setAlignment(config.alignment.to_qt_alignment_flag())
        if config.direction:
            layout.setDirection(config.direction.to_q_box_layout_direction())
        if config.areas:
            for area_config in config.areas:
                area_config.layout.debug = self.config.debug
                widget = AreasLayout(
                    self, config=cast(MainUILayoutConfig, area_config.layout)
                )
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
            layout.setAlignment(config.alignment.to_qt_alignment_flag())
        if config.direction:
            layout.setDirection(config.direction.to_q_box_layout_direction())

        if config.areas:
            for area_config in config.areas:
                area_config.layout.debug = self.config.debug
                widget = AreasLayout(
                    self, config=cast(MainUILayoutConfig, area_config.layout)
                )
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
                area_config.layout.debug = self.config.debug
                widget = AreasLayout(
                    self, config=cast(MainUILayoutConfig, area_config.layout)
                )
                if area_config.name:
                    self.areas[area_config.name] = widget
                    widget.setObjectName(area_config.name)
                self.areas.update(widget.areas)
                layout.addWidget(widget, area_config.row, area_config.column)

        return layout

    def create_layout(
        self, config: MainUILayoutConfig
    ) -> QVBoxLayout | QHBoxLayout | QGridLayout:
        logger.info(f"create_layout {config}")
        if isinstance(config, MainUIVBoxLayoutConfig):
            return self.create_vertical_box_layout(config=config)

        elif isinstance(config, MainUIHBoxLayoutConfig):
            return self.create_horizontal_box_layout(config=config)

        elif isinstance(config, MainUIGridLayoutConfig):
            return self.create_grid_layout(config=config)

    def _addWidget(self, widget: QWidget):
        if isinstance(self._layout, QVBoxLayout) or isinstance(
            self._layout, QHBoxLayout
        ):
            self._layout.addWidget(widget)
        else:
            raise Exception("Cant add widget to layout")

    def addWidget(self, widget: QWidget, area_name: str):
        area = self.areas.get(area_name)
        if area:
            area._addWidget(widget=widget)

    def render_area_name(self):
        if self.objectName():
            # 2. Set up painter
            painter = QPainter(self)

            # 3. Customize Font/Color
            font = QFont("Arial", 20)
            painter.setFont(font)
            painter.setPen(QColor(200, 200, 200, 100))  # Light gray, transparent

            # 4. Draw object name in the center
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, self.objectName()
            )
            painter.end()

    def paintEvent(self, event):
        # 1. Call super().paintEvent(event) first for standard painting
        # (if you want the text ON TOP of the background)
        super().paintEvent(event)

        if self.config.debug:
            self.render_area_name()
