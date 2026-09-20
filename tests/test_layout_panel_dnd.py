"""L2b: свойства узла в UI, DnD виджетов, вырезать/вставить (UC8, UC11, UC12)."""

import pytest
from PySide6.QtWidgets import QApplication  # pylint: disable=no-name-in-module

from app.lib.component.ui.config_editor.layout_panel import LayoutPanel
from app.lib.component.ui.config_editor.model import EditorModel
from app.lib.dto.component.ui.main.config import (
    MainUIHDirection,
    MainUIWidgetType,
)

OVERLAY = {
    "layout": {
        "type": "vbox",
        "areas": [
            {"name": "top", "layout": {"type": "vbox"}},
            {"name": "bottom", "layout": {"type": "vbox"}},
        ],
    },
    "widgets": [{"type": "bpm_info", "area": "top"}],
}

COMPONENT = {
    "type": "ui_main",
    "name": "main-ui",
    "main_window": {"overlay": OVERLAY},
}


def make_panel():
    """Панель с автодеструктором: deleteLater + processEvents при сборке.

    Без явного удаления панелей Qt-объекты умирают во время разрушения
    QApplication на выходе pytest → segfault (краш в libpython при
    финализации).
    """
    import weakref

    model = EditorModel.from_config_data({"components": [COMPONENT], "connections": []})
    panel = LayoutPanel(model)

    def _cleanup(_ref=weakref.ref(panel)):
        instance = _ref()
        if instance is not None:
            instance.deleteLater()
        app = QApplication.instance()
        if app is not None:
            app.processEvents()

    weakref.finalize(panel, _cleanup)
    return panel


# --------------------------- UC8: свойства узла ---------------------------


class TestNodeProps:
    def test_current_props_of_zone(self, qapp):
        panel = make_panel()
        props = panel.node_props("top")
        assert props["name"] == "top"
        assert props["kind"] == "vbox"
        assert props["alignment"] == []

    def test_current_props_of_leaf_widget(self, qapp):
        panel = make_panel()
        assert panel.node_props("top")["name"] == "top"

    def test_set_alignment_applies(self, qapp):
        panel = make_panel()
        panel.set_node_alignment("top", ["center"])
        panel.apply()
        from app.lib.config.component.ui.main.schema import (
            MainUIMainWindowOverlayConfigSchema,
        )

        overlay = MainUIMainWindowOverlayConfigSchema().load(
            panel.model.find_component("main-ui")["main_window"]["overlay"]
        )
        top = overlay.layout.areas[0]
        assert [a.value for a in top.layout.alignment] == ["center"]

    def test_set_direction_applies(self, qapp):
        panel = make_panel()
        panel.set_node_direction("bottom", "left_to_right")
        panel.apply()
        from app.lib.config.component.ui.main.schema import (
            MainUIMainWindowOverlayConfigSchema,
        )

        overlay = MainUIMainWindowOverlayConfigSchema().load(
            panel.model.find_component("main-ui")["main_window"]["overlay"]
        )
        bottom = overlay.layout.areas[1]
        assert type(bottom.layout).__name__ == "MainUIHBoxLayoutConfig"
        assert bottom.layout.direction.value == "left_to_right"

    def test_props_dialog_opens_without_error(self, qapp):
        panel = make_panel()
        # программный вызов с автоподтверждением (dialog auto-accept)
        panel.confirm_props = False
        panel.open_props_dialog("top")  # не должно падать


# --------------------------- UC11: DnD виджетов ---------------------------


class TestMoveWidget:
    def test_move_widget_between_areas(self, qapp):
        panel = make_panel()
        panel.move_widget(MainUIWidgetType.BPM_INFO, "bottom")
        assert panel.widget_places()[MainUIWidgetType.BPM_INFO] == "bottom"

    def test_move_widget_to_unknown_area_raises(self, qapp):
        panel = make_panel()
        with pytest.raises(Exception):
            panel.move_widget(MainUIWidgetType.BPM_INFO, "nope")

    def test_drag_payload_roundtrip(self, qapp):
        panel = make_panel()
        mime = panel.widget_mime_payload(MainUIWidgetType.BPM_INFO)
        assert panel.widget_type_from_mime(mime) is MainUIWidgetType.BPM_INFO

    def test_bad_mime_returns_none(self, qapp):
        panel = make_panel()
        assert panel.widget_type_from_mime(b"garbage") is None


# --------------------------- UC12: вырезать/вставить ---------------------------


class TestCutPaste:
    def test_cut_then_paste_subtree(self, qapp):
        panel = make_panel()
        panel.confirm_removals = False
        cut = panel.cut_subtree("top")
        assert cut == ["top"]
        assert "top" not in panel.area_names()
        pasted = panel.paste_subtree("bottom")
        assert pasted in panel.area_names()
        assert panel.widget_places()[MainUIWidgetType.BPM_INFO] == pasted

    def test_paste_without_clipboard_raises(self, qapp):
        panel = make_panel()
        with pytest.raises(Exception):
            panel.paste_subtree("bottom")

    def test_paste_renames_on_collision(self, qapp):
        panel = make_panel()
        panel.confirm_removals = False
        panel.cut_subtree("top")
        # вставляем туда, где после вставки появится «top» рядом с новым top
        panel.insert_area("bottom", position="after")  # bottom-2
        panel.rename_area("bottom-2", "top")
        pasted = panel.paste_subtree("bottom")
        assert pasted != "top"
        assert pasted in panel.area_names()
        names = panel.area_names()
        assert len(names) == len(set(names))

    def test_cut_clears_clipboard_after_paste(self, qapp):
        panel = make_panel()
        panel.confirm_removals = False
        panel.cut_subtree("top")
        panel.paste_subtree("bottom")
        with pytest.raises(Exception):
            panel.paste_subtree("bottom")
