"""Применение темы приложения (этапы 1 и 4 плана «Дизайн-система»).

Статические QSS (сгенерированы scripts/gen_qss.py из tokens.json: dark и
light) + Fusion-база с палитрой темы. Вызывается один раз при старте
(main.py: create_app). Тема выбирается в конфиге: секция editor.theme
('dark' — дефолт, 'light'); в рантайме не переключается.
"""

import logging
import os

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QFile

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication, QStyleFactory

logger = logging.getLogger(__name__)

AVAILABLE_THEMES = ("dark", "light")
DEFAULT_THEME = "dark"


def _qss_path(theme: str) -> str:
    """Путь к QSS темы: PyInstaller (MEIPASS) или рядом с модулем."""
    name = "showtime.qss" if theme == "dark" else f"showtime-{theme}.qss"
    meipass = os.environ.get("_MEIPASS") or None
    if meipass:
        candidate = os.path.join(meipass, "app", "ui", name)
        if os.path.exists(candidate):
            return candidate
    return os.path.join(os.path.dirname(__file__), name)


def load_theme(app: QApplication, theme: str = DEFAULT_THEME) -> None:
    """Применить тему один раз: Fusion + палитра + статический QSS."""
    if theme not in AVAILABLE_THEMES:
        logger.warning("Unknown theme %r — falling back to %r", theme, DEFAULT_THEME)
        theme = DEFAULT_THEME
    from app.ui import tokens

    tokens.set_theme(theme)
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(_palette(theme))
    qss_file = QFile(_qss_path(theme))
    if qss_file.open(QFile.OpenModeFlag.ReadOnly | QFile.OpenModeFlag.Text):
        app.setStyleSheet(bytes(qss_file.readAll().data()).decode("utf-8"))
    else:
        # QSS нет (не собрали) — остаётся Fusion-палитра, не падаем
        logger.warning("QSS not found at %s — theme QSS skipped", _qss_path(theme))


def _palette(theme: str) -> QPalette:
    """Палитра темы (Fusion-dark / Fusion-light хуки)."""
    if theme == "light":
        return _light_palette()
    return _dark_palette()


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


def _light_palette() -> QPalette:
    """Светлая QPalette (заготовка tokens.json theme.light)."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#1F2329"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#F5F6F8"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1F2329"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#F5F6F8"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#1F2329"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#D0E2FF"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#1F2329"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#F5F6F8"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#1F2329"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#9AA3B2"))
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#9AA3B2")
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.ButtonText,
        QColor("#9AA3B2"),
    )
    return palette


__all__ = ["AVAILABLE_THEMES", "DEFAULT_THEME", "load_theme"]
