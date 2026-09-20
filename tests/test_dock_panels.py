"""Тесты этапа A9: панели-контейнеры (docks.panels) — схема и валидация."""

import pytest
from marshmallow import ValidationError

from app.lib.config.component.schema import ComponentConfigSchema
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.config.data import ConfigDataSchema
from app.lib.dto.component.ui.main.config import MainUIComponentConfig


def _load_main_window(main_window: dict) -> MainUIComponentConfig:
    component: dict = {
        "name": "ui",
        "type": "ui_main",
        "main_window": main_window,
    }
    config = MainUIComponentConfigSchema().load(component)
    assert isinstance(config, MainUIComponentConfig) and config.main_window is not None
    return config


class TestPanelsSchema:
    def test_panels_load(self):
        """Панель-контейнер: id/title/area/tab_with/size + список вкладок."""
        config = _load_main_window(
            {
                "docks": {
                    "panels": [
                        {
                            "id": "mix",
                            "title": "Микс",
                            "area": "right",
                            "tab_with": "other",
                            "size": 300,
                            "tabs": ["bpm_info", "beat_info"],
                        }
                    ]
                }
            }
        )
        docks = config.main_window.docks
        assert docks is not None
        panel = docks.panels[0]
        assert panel.id == "mix"
        assert panel.title == "Микс"
        assert panel.area.value == "right"
        assert panel.tab_with == "other"
        assert panel.size == 300
        assert [[t.value for t in g.widgets] for g in panel.tabs] == [
            ["bpm_info"],
            ["beat_info"],
        ]

    def test_multi_widget_tab_load(self):
        """Вкладка-группа: несколько виджетов в одной вкладке."""
        config = _load_main_window(
            {
                "docks": {
                    "panels": [
                        {
                            "id": "mix",
                            "tabs": [
                                {
                                    "title": "Mix",
                                    "widgets": ["bpm_info", "beat_info"],
                                }
                            ],
                        }
                    ]
                }
            }
        )
        docks = config.main_window.docks
        assert docks is not None
        (tab,) = docks.panels[0].tabs
        assert tab.title == "Mix"
        assert [t.value for t in tab.widgets] == ["bpm_info", "beat_info"]

    def test_empty_tab_widgets_rejected(self):
        """Вкладка без виджетов не имеет смысла."""
        with pytest.raises(ValidationError):
            _load_main_window(
                {"docks": {"panels": [{"id": "a", "tabs": [{"widgets": []}]}]}}
            )

    def test_panels_default_empty(self):
        """Доки без panels и widgets: оба списка пусты, окно — старый режим."""
        docks = _load_main_window({"docks": {}}).main_window.docks
        assert docks is not None
        assert docks.panels == []

    def test_dump_load_roundtrip(self):
        """dump -> load сохраняет panels (включая dock_state рядом)."""
        config = _load_main_window(
            {
                "docks": {
                    "panels": [{"id": "mix", "tabs": ["bpm_info"], "area": "left"}],
                    "dock_state": "AAAAbase64==",
                }
            }
        )
        dumped = ComponentConfigSchema().dump_component(config)
        docks = dumped["main_window"]["docks"]
        assert docks["dock_state"] == "AAAAbase64=="
        assert docks["panels"][0]["id"] == "mix"
        assert docks["panels"][0]["tabs"] == [{"widgets": ["bpm_info"]}]
        reloaded = MainUIComponentConfigSchema().load(dumped)
        reloaded_docks = reloaded.main_window.docks
        assert reloaded_docks is not None
        assert [p.id for p in reloaded_docks.panels] == ["mix"]

    def test_legacy_widgets_migrate_to_panels(self):
        """Легаси: widgets -> панели по одной на виджет (id = type.value).

        tab_with ссылался на type.value — он же теперь id синтезированной
        панели, поэтому старые dock-вкладки остаются связанными.
        """
        config = _load_main_window(
            {
                "docks": {
                    "widgets": [
                        {"type": "bpm_info", "area": "left", "size": 240},
                        {"type": "beat_info", "area": "left", "tab_with": "bpm_info"},
                    ]
                }
            }
        )
        docks = config.main_window.docks
        assert docks is not None
        assert [
            (p.id, [[t.value for t in g.widgets] for g in p.tabs]) for p in docks.panels
        ] == [
            ("bpm_info", [["bpm_info"]]),
            ("beat_info", [["beat_info"]]),
        ]
        assert docks.panels[1].tab_with == "bpm_info"
        assert docks.panels[0].size == 240

    def test_migration_skipped_when_panels_present(self):
        """С заданными panels легаси-widgets не мигрируется и не дублируется."""
        docks = _load_main_window(
            {
                "docks": {
                    "panels": [{"id": "mix", "tabs": ["bpm_info"]}],
                    "widgets": [{"type": "beat_info", "area": "left"}],
                }
            }
        ).main_window.docks
        assert docks is not None
        assert [p.id for p in docks.panels] == ["mix"]


class TestPanelsValidation:
    def test_duplicate_widget_type_rejected(self):
        """Тип виджета не может жить в двух панелях (один экземпляр на тип)."""
        with pytest.raises(ValidationError) as exc:
            _load_main_window(
                {
                    "docks": {
                        "panels": [
                            {"id": "a", "tabs": ["bpm_info"]},
                            {"id": "b", "tabs": ["bpm_info", "beat_info"]},
                        ]
                    }
                }
            )
        assert "already" in str(exc.value.messages)

    def test_empty_tabs_rejected(self):
        """Пустая панель не имеет смысла: минимум одна вкладка."""
        with pytest.raises(ValidationError) as exc:
            _load_main_window({"docks": {"panels": [{"id": "a", "tabs": []}]}})
        assert "at least one" in str(exc.value.messages)

    def test_duplicate_panel_id_rejected(self):
        """id панели уникален (это ключ dock_state и objectName)."""
        with pytest.raises(ValidationError) as exc:
            _load_main_window(
                {
                    "docks": {
                        "panels": [
                            {"id": "a", "tabs": ["bpm_info"]},
                            {"id": "a", "tabs": ["beat_info"]},
                        ]
                    }
                }
            )
        assert "Duplicate" in str(exc.value.messages)

    def test_unknown_widget_type_in_tabs_rejected(self):
        with pytest.raises(ValidationError):
            _load_main_window({"docks": {"panels": [{"id": "a", "tabs": ["nope"]}]}})


class TestOverlayDocksCrossValidation:
    @staticmethod
    def _data(main_window: dict) -> dict:
        return {
            "components": [
                {
                    "name": "ui",
                    "type": "ui_main",
                    "main_window": main_window,
                }
            ],
            "connections": [],
        }

    def test_widget_in_overlay_and_panel_rejected(self):
        """Тип в оверлее И в панели — ошибка кросс-валидации конфига."""
        data = self._data(
            {
                "overlay": {
                    "layout": {
                        "type": "vbox",
                        "areas": [{"name": "a", "layout": {"type": "vbox"}}],
                    },
                    "widgets": [{"type": "bpm_info", "area": "a"}],
                },
                "docks": {"panels": [{"id": "p", "tabs": ["bpm_info"]}]},
            }
        )
        with pytest.raises(ValidationError) as exc:
            ConfigDataSchema().load(data)
        assert "both in overlay and docks" in str(exc.value.messages)

    def test_widget_in_overlay_and_legacy_widgets_rejected(self):
        """Тот же запрет для легаси-записи docks.widgets."""
        data = self._data(
            {
                "overlay": {
                    "layout": {
                        "type": "vbox",
                        "areas": [{"name": "a", "layout": {"type": "vbox"}}],
                    },
                    "widgets": [{"type": "bpm_info", "area": "a"}],
                },
                "docks": {"widgets": [{"type": "bpm_info", "area": "left"}]},
            }
        )
        with pytest.raises(ValidationError) as exc:
            ConfigDataSchema().load(data)
        assert "both in overlay and docks" in str(exc.value.messages)

    def test_disjoint_placement_passes(self):
        """Разные типы в оверлее и панелях — конфиг валиден."""
        data = self._data(
            {
                "overlay": {
                    "layout": {
                        "type": "vbox",
                        "areas": [{"name": "a", "layout": {"type": "vbox"}}],
                    },
                    "widgets": [{"type": "beat_info", "area": "a"}],
                },
                "docks": {"panels": [{"id": "p", "tabs": ["bpm_info"]}]},
            }
        )
        ConfigDataSchema().load(data)

    def test_spacer_in_both_overlay_and_docks_passes(self):
        """spacer легитимен в обоих местах (редакторы дубликат разрешают)."""
        data = self._data(
            {
                "overlay": {
                    "layout": {
                        "type": "vbox",
                        "areas": [{"name": "a", "layout": {"type": "vbox"}}],
                    },
                    "widgets": [{"type": "spacer", "area": "a"}],
                },
                "docks": {"panels": [{"id": "p", "tabs": ["spacer"]}]},
            }
        )
        ConfigDataSchema().load(data)
