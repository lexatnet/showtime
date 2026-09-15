"""Тесты дизайн-системы (этап 1): генерация QSS и применение темы."""

import json
from pathlib import Path

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPalette

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication

from scripts.gen_qss import (
    OUTPUT_PATH,
    TOKENS_PATH,
    check_output,
    collect_tokens,
    flatten_tokens,
    generate_qss,
)


def test_tokens_file_exists_and_valid_json():
    tokens = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
    assert "dark" in tokens["themes"]
    assert "light" in tokens["themes"]


def test_flatten_tokens_nested():
    flat = flatten_tokens({"bg": {"base": "#111"}, "$comment": "skip"})
    assert flat == {"bg_base": "#111"}


def test_collect_tokens_contains_template_names():
    tokens = json.loads(TOKENS_PATH.read_text(encoding="utf-8"))
    values = collect_tokens(tokens, "dark")
    for name in (
        "bg_base", "bg_surface", "accent_base", "selection_bg",
        "geometry_radius_sm", "geometry_radius_md",
        "geometry_control_button_height", "geometry_control_input_height",
        "geometry_control_button_min_width", "theme",
    ):
        assert name in values, name


def test_generate_qss_no_unfilled_tokens():
    qss = generate_qss("dark")
    check_output(qss)
    assert "%(" not in qss
    assert "#14161A" in qss  # bg/base тёмной темы


def test_generate_qss_light_uses_light_tokens():
    qss = generate_qss("light")
    assert "#FFFFFF" in qss


def test_generated_file_matches_generator():
    # файл в репозитории сгенерирован для темы dark
    assert OUTPUT_PATH.exists()
    assert generate_qss("dark") == OUTPUT_PATH.read_text(encoding="utf-8")


def test_theme_load_applies_qss_and_palette(qapp):
    from app.ui.theme import _dark_palette, load_theme

    assert isinstance(qapp, QApplication)
    load_theme(qapp)
    assert qapp.styleSheet().startswith("/* showtime.qss")
    # тёмная палитра применена (Fusion setStyle уходит под QSS-обёртку —
    # objectName у app.style() пустой, поэтому проверяем по палитре)
    assert (
        qapp.palette().color(QPalette.ColorRole.Window) == QColor("#14161A")
    )
    assert _dark_palette().color(QPalette.ColorRole.Base) == QColor("#101216")
