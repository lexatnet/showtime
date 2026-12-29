"""Автосохранение dock-раскладки в конфиг-файл (END STATE)."""

import json

import pytest

from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.config.config import Config
from app.lib.config.data import ConfigDataSchema

# type: ignore[arg-type] для фейковых args и schema.load — намеренно


def _fake_args(path: str):
    return type("Args", (), {"config_file_path": path})()


def _load_ui_config(main_window: dict):
    return MainUIComponentConfigSchema().load(
        {"name": "ui", "type": "ui_main", "main_window": main_window}
    )


def _write_config(tmp_path, docks: dict | None) -> str:
    """Минимальный валидный конфиг с ui_main (опционально с docks)."""
    main_window: dict = {}
    if docks is not None:
        main_window["docks"] = docks
    config = {
        "components": [
            {
                "name": "ui",
                "type": "ui_main",
                "main_window": main_window,
            },
            {
                "name": "meta",
                "type": "metadata_json",
                "path": "meta.json",
            },
        ],
        "connections": [],
    }
    path = tmp_path / "showtime-config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return str(path)


def _read_docks(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as config_file:
        raw = json.load(config_file)
    component = next(
        c for c in raw["components"] if c["name"] == "ui"
    )
    return component["main_window"]["docks"]


class TestSaveDocksLayout:
    def test_end_state_dock_state_written(self, tmp_path):
        """Запустили, закрыли — dock_state/overlay_visible изменились в JSON."""
        path = _write_config(
            tmp_path, {"widgets": [{"type": "bpm_info", "area": "left"}]}
        )
        args = _fake_args(path)
        config = Config(args)  # type: ignore[arg-type]
        config.save_docks_layout(
            component_name="ui",
            dock_state="AAAAbase64state==",
            overlay_visible=False,
        )
        docks = _read_docks(path)
        assert docks["dock_state"] == "AAAAbase64state=="
        assert docks["overlay_visible"] is False
        # файл остаётся валидным конфигом
        with open(path, "r", encoding="utf-8") as config_file:
            ConfigDataSchema().load(json.load(config_file))

    def test_unknown_sections_preserved(self, tmp_path):
        """Ключи main_window вне известного набора (нижний уровень) сохраняются."""
        path = _write_config(tmp_path, {"widgets": []})
        with open(path, "r", encoding="utf-8") as config_file:
            raw = json.load(config_file)
        # кастомная секция на уровне docks (строгая схема отвергает
        # неизвестные ключи на уровне components, но наш метод правит
        # только docks; ключи docks не проверяются схемой кроме известного
        # набора — проверяем неизменность сторонних ключей ДРУГОГО компонента)
        raw["components"][1]["path"] = "meta-other.json"
        with open(path, "w", encoding="utf-8") as config_file:
            json.dump(raw, config_file)

        args = _fake_args(path)
        config = Config(args)  # type: ignore[arg-type]
        config.save_docks_layout(
            component_name="ui", dock_state="S==", overlay_visible=True
        )
        with open(path, "r", encoding="utf-8") as config_file:
            after = json.load(config_file)
        meta = next(c for c in after["components"] if c["name"] == "meta")
        assert meta["path"] == "meta-other.json"
        docks = _read_docks(path)
        assert docks["dock_state"] == "S=="

    def test_invalid_result_file_not_corrupted(self, tmp_path, monkeypatch):
        """Ошибка валидации/записи: исходный файл не тронут, выход без ридов."""
        from marshmallow import ValidationError

        path = _write_config(
            tmp_path, {"widgets": [{"type": "bpm_info", "area": "left"}]}
        )
        with open(path, "r", encoding="utf-8") as config_file:
            before = config_file.read()

        config = Config(_fake_args(path))  # type: ignore[arg-type]
        monkeypatch.setattr(
            ConfigDataSchema, "load", lambda self, data: (_ for _ in ()).throw(
                ValidationError({"boom": "invalid"})
            )
        )
        config.save_docks_layout("ui", "S==", True)  # не роняет
        with open(path, "r", encoding="utf-8") as config_file:
            after = config_file.read()
        assert after == before

    def test_missing_file_no_crash(self, tmp_path):
        config = Config.__new__(Config)
        config.config_file_path = str(tmp_path / "no-such-config.json")
        config.save_docks_layout("ui", "S==", True)  # не роняет

    def test_non_ui_component_untouched(self, tmp_path):
        """Правится только секция указанного компонента."""
        path = _write_config(
            tmp_path, {"widgets": [{"type": "bpm_info", "area": "left"}]}
        )
        config = Config(_fake_args(path))  # type: ignore[arg-type]
        config.save_docks_layout(
            component_name="meta", dock_state="X==", overlay_visible=False
        )
        with open(path, "r", encoding="utf-8") as config_file:
            raw = json.load(config_file)
        meta = next(c for c in raw["components"] if c["name"] == "meta")
        assert "docks" not in meta.get("main_window", {})


class TestComponentLayoutSave:
    def test_host_exit_saves_layout(self, tmp_path, qapp):
        """END STATE: host on_exit -> dock_state записан в файл."""
        from app.lib.component.ui.main.component import MainUIComponent
        from app.lib.dto.component.ui.main.config import MainUIWidgetType

        path = _write_config(
            tmp_path, {"widgets": [{"type": "bpm_info", "area": "left"}]}
        )
        config = Config(_fake_args(path))  # type: ignore[arg-type]

        ui = MainUIComponent(
            parent=None,
            component_config=_load_ui_config(
                {"docks": {"widgets": [{"type": "bpm_info", "area": "left"}]}}
            ),
            app_config=config,  # type: ignore[arg-type]
        )
        assert ui.config_path == config.config_file_path

        window = ui.ui_main_window
        assert window.config_path == config.config_file_path
        window.docks["bpm_info"].setFloating(True)
        window.close()  # closeEvent: dock_state -> DTO

        ui.on_application_exit()  # вызов Host.on_exit
        docks = _read_docks(path)
        assert docks["dock_state"] is not None
        assert len(docks["dock_state"]) > 10

    def test_without_config_path_noop(self, qapp):
        from app.lib.component.ui.main.component import MainUIComponent

        ui = MainUIComponent(
            parent=None,
            component_config=_load_ui_config({}),
        )
        ui.save_layout_to_config()  # не роняет, ничего не пишет
        ui.deleteLater()
