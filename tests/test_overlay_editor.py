"""Тесты этапа A4.5: редактор оверлея (модель Qt-free + контроллер offscreen)."""

import copy

import pytest

from app.lib.component.ui.main.overlay_editor import (
    ExceptionOverlayEditor,
    OverlayEditorModel,
    iter_area_refs,
)
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import (
    MainUIGridAreaConfig,
    MainUIGridLayoutConfig,
    MainUIHBoxLayoutConfig,
    MainUILayoutType,
    MainUIVBoxLayoutConfig,
    MainUIWidgetType,
)

_OVERLAY = {
    "layout": {
        "type": "grid",
        "rows": [
            {"stretch_factor": 1, "row": 0},
            {"stretch_factor": 1, "row": 1},
        ],
        "columns": [{"stretch_factor": 1, "column": 0}],
        "areas": [
            {"name": "top", "row": 0, "column": 0, "layout": {"type": "vbox"}},
            {"name": "bottom", "row": 1, "column": 0, "layout": {"type": "vbox"}},
        ],
    },
    "widgets": [
        {"type": "bpm_info", "area": "top"},
        {"type": "beat_info", "area": "bottom"},
    ],
}


def _load_overlay_dict() -> dict:
    """Секции конфига через схему (как в рабочем конфиге)."""
    component = MainUIComponentConfigSchema().load(
        {"name": "ui", "type": "ui_main", "main_window": {"overlay": _OVERLAY}}
    )
    assert component.main_window is not None
    assert component.main_window.overlay is not None
    return component.main_window.overlay


class TestOverlayEditorModel:
    def test_area_names_recursive(self):
        model = OverlayEditorModel(_load_overlay_dict())
        assert set(model.area_names()) == {"top", "bottom"}

    def test_move_widget(self):
        model = OverlayEditorModel(_load_overlay_dict())
        model.move_widget(MainUIWidgetType.BPM_INFO, "bottom")
        widget = model.find_widget(MainUIWidgetType.BPM_INFO)
        assert widget is not None
        assert widget.area == "bottom"

    def test_move_unknown_area_raises(self):
        model = OverlayEditorModel(_load_overlay_dict())
        with pytest.raises(ExceptionOverlayEditor):
            model.move_widget(MainUIWidgetType.BPM_INFO, "nowhere")

    def test_move_unplaced_widget_raises(self):
        model = OverlayEditorModel(_load_overlay_dict())
        with pytest.raises(ExceptionOverlayEditor):
            model.move_widget(MainUIWidgetType.WAVEFORM_INFO, "top")

    def test_add_widget_and_duplicate_forbidden(self):
        model = OverlayEditorModel(_load_overlay_dict())
        model.add_widget(MainUIWidgetType.WAVEFORM_INFO, "top")
        widget = model.find_widget(MainUIWidgetType.WAVEFORM_INFO)
        assert widget is not None
        with pytest.raises(ExceptionOverlayEditor):
            model.add_widget(MainUIWidgetType.WAVEFORM_INFO, "top")

    def test_remove_widget(self):
        model = OverlayEditorModel(_load_overlay_dict())
        model.remove_widget(MainUIWidgetType.BPM_INFO)
        assert model.find_widget(MainUIWidgetType.BPM_INFO) is None

    def test_add_section_vbox(self):
        model = OverlayEditorModel(_load_overlay_dict())
        model.add_section("top", "top_left", layout_type="vbox")
        assert "top_left" in model.area_names()
        layout = model.overlay.layout
        top = next(a for a in layout.areas if a.name == "top")
        assert isinstance(top.layout, MainUIVBoxLayoutConfig)
        assert top.layout.areas[0].name == "top_left"

    def test_add_section_hbox(self):
        model = OverlayEditorModel(_load_overlay_dict())
        model.add_section("bottom", "bottom_row", layout_type="hbox")
        layout = model.overlay.layout
        bottom = next(a for a in layout.areas if a.name == "bottom")
        assert isinstance(bottom.layout, MainUIVBoxLayoutConfig)
        child = bottom.layout.areas[0]
        assert child.name == "bottom_row"
        assert isinstance(child.layout, MainUIHBoxLayoutConfig)

    def test_add_duplicate_name_raises(self):
        model = OverlayEditorModel(_load_overlay_dict())
        with pytest.raises(ExceptionOverlayEditor):
            model.add_section("top", "top")

    def test_rename_section_updates_widget_refs(self):
        model = OverlayEditorModel(_load_overlay_dict())
        model.rename_section("top", "header")
        assert set(model.area_names()) == {"header", "bottom"}
        widget = model.find_widget(MainUIWidgetType.BPM_INFO)
        assert widget is not None
        assert widget.area == "header"

    def test_remove_section_with_widgets_forbidden(self):
        model = OverlayEditorModel(_load_overlay_dict())
        with pytest.raises(ExceptionOverlayEditor):
            model.remove_section("top")

    def test_remove_section_empty_ok(self):
        model = OverlayEditorModel(_load_overlay_dict())
        model.remove_widget(MainUIWidgetType.BPM_INFO)
        model.remove_section("top")
        assert "top" not in model.area_names()

    def test_remove_grid_section(self):
        """Удаление секции из grid-контейнера (areas list, не None)."""
        model = OverlayEditorModel(_load_overlay_dict())
        model.remove_widget(MainUIWidgetType.BPM_INFO)
        model.remove_widget(MainUIWidgetType.BEAT_INFO)
        model.remove_section("top")
        model.remove_section("bottom")
        assert model.area_names() == []

    def test_roundtrip_through_schema_dump_load(self):
        """Правки сериализуются и загружаются схемой (валидный конфиг)."""
        from app.lib.component.ui.main.overlay_editor import (
            OverlayEditorController as _C,  # noqa: F401  (импорт путей)
        )
        from app.lib.config.component.schema import ComponentConfigSchema
        from app.lib.config.component.ui.main.schema import (
            MainUIMainWindowOverlayConfigSchema,
        )

        model = OverlayEditorModel(_load_overlay_dict())
        model.move_widget(MainUIWidgetType.BPM_INFO, "bottom")
        dumped_raw = MainUIMainWindowOverlayConfigSchema().dump(model.overlay)
        dumped = ComponentConfigSchema._drop_none(dumped_raw)
        reloaded = MainUIMainWindowOverlayConfigSchema().load(dumped)
        bpm = reloaded.widgets[0]
        assert bpm.area == "bottom"

    def test_copy_isolation(self):
        """Правки не трогают исходный DTO (deepcopy в контроллере)."""
        dto = _load_overlay_dict()
        model = OverlayEditorModel(copy.deepcopy(dto))
        model.move_widget(MainUIWidgetType.BPM_INFO, "bottom")
        assert dto.widgets[0].area == "top"


class TestOverlayEditorController:
    @pytest.fixture()
    def window(self, qapp):
        from app.lib.component.ui.main.main_window import MainWindow
        from app.lib.component.ui.main.overlay_editor import (
            OverlayEditorController,
        )
        from app.lib.component.ui.main.overlay_factory import OverlayFactory

        component = MainUIComponentConfigSchema().load(
            {"name": "ui", "type": "ui_main", "main_window": {"overlay": _OVERLAY}}
        )
        w = MainWindow(config=component.main_window)
        w.show()
        qapp.processEvents()
        w._overlay_editor = OverlayEditorController(w, w._overlay_factory)
        yield w
        w.deleteLater()

    def test_enter_adds_frames_and_drops(self, window, qapp):
        """Режим: рамки секций (debug) и AcceptDrops на секциях."""
        window._overlay_editor.enter()
        qapp.processEvents()
        overlay = window.overlay
        assert overlay is not None
        assert overlay.debug is True
        assert all(a.debug for a in overlay.areas.values())
        assert all(a.acceptDrops() for a in overlay.areas.values())

    def test_drop_moves_widget(self, window, qapp):
        """Drop виджета в другую секцию переставляет area-ссылку."""
        window._overlay_editor.enter()
        moved = window._overlay_editor.handle_drop(
            "bottom", MainUIWidgetType.BPM_INFO
        )
        assert moved
        overlay = window.overlay
        assert overlay is not None
        # пересборка: виджет реально в секции bottom
        bottom = overlay.areas["bottom"]
        children = [
            child for child in bottom.children() if child.isWidgetType()
        ]
        # виджет BpmInfo не именованный; проверяем через тип
        from app.lib.component.ui.main.bpm_info import BpmInfo

        assert any(isinstance(child, BpmInfo) for child in children)

    def test_cancel_restores_original(self, window, qapp):
        """Откат: оверлей пересобран из исходного DTO, рамки сняты."""
        window._overlay_editor.enter()
        window._overlay_editor.handle_drop("bottom", MainUIWidgetType.BPM_INFO)
        window._overlay_editor.cancel()
        qapp.processEvents()
        overlay = window.overlay
        assert overlay is not None
        assert overlay.debug is False
        top = overlay.areas["top"]
        from app.lib.component.ui.main.bpm_info import BpmInfo

        children = [c for c in top.children() if c.isWidgetType()]
        assert any(isinstance(c, BpmInfo) for c in children)
        assert window.config is not None
        assert window.config.overlay is not None
        assert window.config.overlay.widgets[0].area == "top"

    def test_commit_applies_and_dumps(self, window, qapp):
        """Коммит: DTO окна обновлён, dict для файла валиден схемой."""
        window._overlay_editor.enter()
        window._overlay_editor.handle_drop("bottom", MainUIWidgetType.BPM_INFO)
        dumped = window._overlay_editor.commit()
        qapp.processEvents()
        assert dumped is not None
        assert dumped["widgets"][0]["area"] == "bottom"
        assert window.config is not None
        assert window.config.overlay is not None
        assert window.config.overlay.widgets[0].area == "bottom"
        # рамки сняты (обычный рендер)
        overlay = window.overlay
        assert overlay is not None
        assert overlay.debug is False
