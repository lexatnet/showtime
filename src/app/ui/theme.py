"""Применение темы приложения (этап 1 плана «Дизайн-система»).

Один статический QSS (сгенерирован scripts/gen_qss.py из tokens.json)
+ Fusion-база с тёмной палитрой — кроссплатформенно (Linux/Windows).
Вызывается один раз при старте (main.py: create_app / run_config_editor).
"""

import os

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QFile

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication, QStyleFactory

_QSS_RESOURCE = ":/app/ui/showtime.qss"


def _qss_path() -> str:
    """Путь к QSS: PyInstaller (MEIPASS) или рядом с модулем."""
    import sys

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = os.path.join(meipass, "app", "ui", "showtime.qss")
        if os.path.exists(candidate):
            return candidate
    return os.path.join(os.path.dirname(__file__), "showtime.qss")


def load_theme(app: QApplication) -> None:
    """Применить тему один раз: Fusion + тёмная палитра + QSS."""
    app.setStyle(QStyleFactory.create("Fusion"))
    palette = _dark_palette()
    app.setPalette(palette)
    qss_file = QFile(_qss_path())
    if qss_file.open(QFile.OpenModeFlag.ReadOnly | QFile.OpenModeFlag.Text):
        app.setStyleSheet(bytes(qss_file.readAll().data()).decode("utf-8"))
    else:
        # QSS нет (не собрали) — остаётся Fusion-палитра, не падаем
        import logging

        logging.getLogger(__name__).warning(
            "showtime.qss not found at %s — theme QSS skipped", _qss_path()
        )


def _dark_palette() -> QPalette:
    """Тёмная QPalette (стандартные хуки Fusion-dark)."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#14161A"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#E6E9EF"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#101216"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#1C1F26"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#E6E9EF"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#242833"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#E6E9EF"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2A4D82"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#E6E9EF"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#242833"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#E6E9EF"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#5C6572"))
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#5C6572")
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.ButtonText,
        QColor("#5C6572"),
    )
    return palette


__all__ = [
    "load_theme",
]
