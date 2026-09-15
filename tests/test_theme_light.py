"""Тесты светлой темы (этап 4): выбор темы через editor.theme конфига."""

import json
from pathlib import Path

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QPalette

from app.lib.config.data import ConfigDataSchema
from app.ui.theme import DEFAULT_THEME, load_theme
from scripts.gen_qss import generate_qss

PROJECT = Path(__file__).resolve().parent.parent


def _config_with_theme(theme: str) -> dict:
    example = json.loads(
        (PROJECT / "showtime-config.example.json").read_text(encoding="utf-8")
    )
    example["editor"] = {"nodes": {}, "theme": theme}
    return example


def test_editor_section_accepts_light_theme():
    data = ConfigDataSchema().load(_config_with_theme("light"))
    assert data.editor["theme"] == "light"


def test_editor_section_rejects_unknown_theme():
    try:
        ConfigDataSchema().load(_config_with_theme("sepia"))
    except Exception as error:  # noqa: BLE001 — ValidationError ожидаем
        assert "theme" in str(error)
    else:
        raise AssertionError("Unknown theme must be rejected")


def test_editor_section_defaults_to_dark():
    example = json.loads(
        (PROJECT / "showtime-config.example.json").read_text(encoding="utf-8")
    )
    assert "editor" not in example or "theme" not in example.get("editor", {})
    # без темы схема отдаёт дефолт dark
    data = {"components": [], "connections": []}
    loaded = ConfigDataSchema().load(data)
    assert loaded.editor is None  # секции нет — None (обратно не пишем)


def test_light_qss_generated_and_differs():
    light = generate_qss("light")
    dark = generate_qss("dark")
    # светлый фон / тёмный текст только в light; тёмный фон — только в dark
    assert "#FFFFFF" in light
    assert "#14161A" not in light
    assert "#14161A" in dark
    # белый в dark — только цвет текста primary-кнопки
    white_lines = [
        line.strip() for line in dark.splitlines() if "#FFFFFF" in line
    ]
    assert all(line.startswith("color:") for line in white_lines)


def test_theme_file_exists():
    assert (PROJECT / "src/app/ui/showtime-light.qss").exists()


def test_load_theme_light_applies_light_palette(qapp):
    load_theme(qapp, "light")
    assert qapp.styleSheet().startswith("/* showtime.qss")
    assert "light" in qapp.styleSheet()[:200]
    assert (
        qapp.palette().color(QPalette.ColorRole.Window) == QColor("#FFFFFF")
    )
    # возврат в тёмную (дефолт) — палитра и QSS меняются
    load_theme(qapp, DEFAULT_THEME)
    assert (
        qapp.palette().color(QPalette.ColorRole.Window) == QColor("#14161A")
    )
    assert "#14161A" in qapp.styleSheet()


def test_load_theme_unknown_falls_back_to_dark(qapp):
    load_theme(qapp, "sepia")
    assert (
        qapp.palette().color(QPalette.ColorRole.Window) == QColor("#14161A")
    )


def test_model_editor_theme_roundtrip():
    from app.lib.component.ui.config_editor.model import EditorModel

    model = EditorModel.from_config_data(_config_with_theme("light"))
    assert model.editor_theme == "light"
    data = model.to_config_data()
    assert data["editor"]["theme"] == "light"

    # dark по умолчанию не пишет theme в editor (если нет узлов)
    model2 = EditorModel.from_config_data({"components": [], "connections": []})
    assert model2.editor_theme == "dark"
    assert "editor" not in model2.to_config_data()
