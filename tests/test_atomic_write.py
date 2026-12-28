"""Атомарная запись конфига: обрыв не портит файл и не оставляет temp."""

import json
import os
from pathlib import Path

import pytest

from app.lib.config.atomic_write import write_json_atomic
from app.lib.config.config import Config
from app.lib.config.data import ConfigDataSchema


def _leftovers(directory) -> list[str]:
    return sorted(p.name for p in directory.iterdir())


def _config_for(path) -> Config:
    """Config по пути файла: argv-подобный объект, как в остальных тестах."""
    args = type("Args", (), {"config_file_path": str(path)})()
    return Config(args)  # type: ignore[arg-type]


class TestWriteJsonAtomic:
    def test_writes_valid_json_and_no_temp_left(self, tmp_path):
        target = tmp_path / "showtime-config.json"
        write_json_atomic(target, {"components": [], "connections": []})

        assert json.loads(target.read_text(encoding="utf-8")) == {
            "components": [],
            "connections": [],
        }
        assert _leftovers(tmp_path) == ["showtime-config.json"]

    def test_failed_dump_keeps_original_bytes(self, tmp_path, monkeypatch):
        """Исключение посреди записи: файл байт-в-байт прежний, temp убран."""
        target = tmp_path / "showtime-config.json"
        target.write_text('{"old": true}', encoding="utf-8")
        before = target.read_bytes()

        def boom(*_args, **_kwargs):
            raise OSError("disk full")

        monkeypatch.setattr(json, "dump", boom)
        with pytest.raises(OSError, match="disk full"):
            write_json_atomic(target, {"new": True})

        assert target.read_bytes() == before
        assert _leftovers(tmp_path) == ["showtime-config.json"]

    def test_failed_replace_keeps_original_bytes(self, tmp_path, monkeypatch):
        """Падение на подмене файла: исходник цел, temp не остаётся."""
        target = tmp_path / "showtime-config.json"
        target.write_text('{"old": true}', encoding="utf-8")
        before = target.read_bytes()

        def boom(*_args, **_kwargs):
            raise OSError("replace failed")

        monkeypatch.setattr(os, "replace", boom)
        with pytest.raises(OSError, match="replace failed"):
            write_json_atomic(target, {"new": True})

        assert target.read_bytes() == before
        assert _leftovers(tmp_path) == ["showtime-config.json"]

    def test_keeps_file_permissions(self, tmp_path):
        """Права исходного конфига сохраняются (mkstemp даёт 0600)."""
        target = tmp_path / "showtime-config.json"
        target.write_text("{}", encoding="utf-8")
        os.chmod(target, 0o640)

        write_json_atomic(target, {"x": 1})

        assert target.stat().st_mode & 0o777 == 0o640


class TestConfigSaveUsesAtomicWrite:
    def test_interrupted_save_leaves_config_intact(self, tmp_path, monkeypatch):
        """save_docks_layout при обрыве записи: файл прежний, temp нет."""
        path = tmp_path / "showtime-config.json"
        path.write_text(
            json.dumps(
                {
                    "components": [
                        {"name": "ui", "type": "ui_main", "main_window": {}},
                    ],
                    "connections": [],
                }
            ),
            encoding="utf-8",
        )
        before = path.read_bytes()
        config = _config_for(path)

        def boom(*_args, **_kwargs):
            raise OSError("disk full")

        monkeypatch.setattr(json, "dump", boom)
        config.save_docks_layout("ui", "S==", True)  # не роняет

        assert path.read_bytes() == before
        assert _leftovers(tmp_path) == ["showtime-config.json"]

    def test_editor_save_is_atomic(self, tmp_path, qapp, monkeypatch):
        """Редактор пишет через write_json_atomic: temp и подмена, не прямой dump."""
        from app.lib.component.ui.config_editor.editor_window import (
            ConfigEditorWindow,
        )
        from app.lib.component.ui.config_editor.model import EditorModel

        example = Path(__file__).parent.parent / "showtime-config.example.json"
        model = EditorModel.from_config_data(
            json.loads(example.read_text(encoding="utf-8"))
        )
        window = ConfigEditorWindow(model)
        target = tmp_path / "saved.json"

        calls: list[str] = []
        real_replace = os.replace

        def spy_replace(src, dst):
            calls.append(str(dst))
            return real_replace(src, dst)

        monkeypatch.setattr(os, "replace", spy_replace)
        assert window.save_to(str(target)) == []
        assert calls == [str(target)]
        assert _leftovers(tmp_path) == ["saved.json"]
        ConfigDataSchema().load(json.loads(target.read_text(encoding="utf-8")))
        window.deleteLater()

    def test_saved_config_still_loads_by_schema(self, tmp_path):
        path = tmp_path / "showtime-config.json"
        path.write_text(
            json.dumps(
                {
                    "components": [
                        {"name": "ui", "type": "ui_main", "main_window": {}},
                    ],
                    "connections": [],
                }
            ),
            encoding="utf-8",
        )
        config = _config_for(path)
        config.save_docks_layout("ui", "S==", False)

        raw = json.loads(path.read_text(encoding="utf-8"))
        ConfigDataSchema().load(raw)
        docks = raw["components"][0]["main_window"]["docks"]
        assert docks == {"dock_state": "S==", "overlay_visible": False}
