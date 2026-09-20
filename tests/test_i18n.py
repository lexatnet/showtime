"""I0: инфраструктура i18n — gettext, секция ui конфига, сборка .mo."""

import importlib.util
import struct
from pathlib import Path

import pytest

from app.lib.config.data import ConfigDataSchema
from app.lib.i18n import _, current_language, set_language


def _script(name: str):
    """Импорт scripts/<name>.py (без пакета scripts, дефис в имени файла)."""
    path = Path(__file__).resolve().parent.parent / "scripts" / name
    spec = importlib.util.spec_from_file_location(name.removesuffix(".py"), path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def reset_language():
    yield
    set_language(None)


class TestSetLanguage:
    def test_default_is_en_and_identity(self):
        assert set_language(None) == "en"
        assert current_language() == "en"
        assert _("Open…") == "Open…"

    def test_unknown_falls_back_to_default(self):
        set_language("de")
        assert current_language() == "en"

    def test_ru_without_catalog_keeps_msgid(self, monkeypatch):
        # каталог не найден (пустой список dir'ов) — исходный текст,
        # язык применён; после build-translations ru.mo существует
        monkeypatch.setattr("app.lib.i18n._locale_dirs", lambda: [])
        assert set_language("ru") == "ru"
        assert _("Open…") == "Open…"

    def test_ru_loads_mo_catalog(self, tmp_path, monkeypatch):
        build_translations = _script("build-translations.py")

        po = (
            'msgid ""\nmsgstr ""\n'
            '"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
            'msgid "Open…"\nmsgstr "Открыть…"\n\n'
            'msgid "Save"\nmsgstr "Сохранить"\n'
        )
        entries = build_translations.parse_po(po)
        mo_dir = tmp_path / "locale" / "ru" / "LC_MESSAGES"
        mo_dir.mkdir(parents=True)
        (mo_dir / "showtime.mo").write_bytes(build_translations.build_mo(entries))
        monkeypatch.setattr(
            "app.lib.i18n._locale_dirs", lambda: [str(tmp_path / "locale")]
        )
        set_language("ru")
        assert _("Open…") == "Открыть…"
        assert _("Save") == "Сохранить"


class TestConfigUiSection:
    def test_absent_ui_is_none_and_valid(self):
        data = ConfigDataSchema().load({"components": [], "connections": []})
        assert data.ui is None

    def test_language_en_default(self):
        data = ConfigDataSchema().load(
            {"components": [], "connections": [], "ui": {}}
        )
        assert data.ui == {}

    def test_language_ru(self):
        data = ConfigDataSchema().load(
            {"components": [], "connections": [], "ui": {"language": "ru"}}
        )
        assert data.ui == {"language": "ru"}

    def test_invalid_language_rejected(self):
        from marshmallow import ValidationError

        with pytest.raises(ValidationError):
            ConfigDataSchema().load(
                {"components": [], "connections": [], "ui": {"language": "de"}}
            )

    def test_dump_none_ui_is_null_or_absent(self):
        data = ConfigDataSchema().load({"components": [], "connections": []})
        dumped: dict = ConfigDataSchema().dump(data)  # type: ignore[assignment]
        assert dumped.get("ui", None) is None


class TestBuildTranslations:
    def test_parse_po_multiline_and_escapes(self):
        build_translations = _script("build-translations.py")

        po = (
            "# comment\n"
            'msgid ""\nmsgstr ""\n\n'
            'msgid "line1\\n"\n'
            '"line2"\n'
            'msgstr "строка1\\n"\n'
            '"строка2"\n\n'
            'msgid "quote \\" here"\nmsgstr "кавычка \\" тут"\n'
        )
        entries = build_translations.parse_po(po)
        assert entries["line1\nline2"] == "строка1\nстрока2"
        assert entries['quote " here'] == 'кавычка " тут'

    def test_mo_format_readable_by_gettext(self, tmp_path):
        import gettext

        build_translations = _script("build-translations.py")

        mo_path = tmp_path / "test.mo"
        mo_path.write_bytes(
            build_translations.build_mo(
                {"": "Content-Type: text/plain; charset=UTF-8\n", "Save": "Сохранить"}
            )
        )
        with open(mo_path, "rb") as f:
            catalog = gettext.GNUTranslations(f)
        assert catalog.gettext("Save") == "Сохранить"

    def test_mo_header_struct(self):
        build_translations = _script("build-translations.py")

        magic = struct.unpack(
            "I", build_translations.build_mo({"a": "b"})[:4]
        )[0]
        assert magic == 0x950412DE
