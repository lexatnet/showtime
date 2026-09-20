"""L3: визуальное поле раскладки (геометрия зон, hover-синхронизация, UC9)."""

import pytest
from PySide6.QtCore import QPointF

from app.lib.component.ui.config_editor.layout_panel import LayoutPanel
from app.lib.dto.component.ui.main.config import MainUIWidgetType

OVERLAY = {
    "layout": {
        "type": "vbox",
        "areas": [
            {"name": "top", "layout": {"type": "vbox"}},
            {"name": "bottom"},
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
    """Панель + weakref-finalize: deleteLater/processEvents при сборке GC.

    Без явного удаления Qt-объекты умирают в gc_collect_harder pytest на
    выходе → segfault (проверено faulthandler: Garbage-collecting → shiboken).
    """
    import weakref

    from app.lib.component.ui.config_editor.model import EditorModel

    model = EditorModel.from_config_data({"components": [COMPONENT], "connections": []})
    panel = LayoutPanel(model)

    def _cleanup(_ref=weakref.ref(panel)):
        instance = _ref()
        if instance is not None:
            instance.deleteLater()
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            app.processEvents()

    weakref.finalize(panel, _cleanup)
    return panel


class TestGeometry:
    def test_zones_match_area_names(self, qapp):
        panel = make_panel()
        panel.show_field()
        zones = panel.field.zone_rects()
        assert set(zones) == {"top", "bottom"}

    def test_vbox_zones_stacked_vertically(self, qapp):
        panel = make_panel()
        panel.show_field()
        top = panel.field.zone_rects()["top"]
        bottom = panel.field.zone_rects()["bottom"]
        assert top.top() < bottom.top()
        assert top.height() < panel.field.scene_rect().height()
        # верхняя и нижняя зоны делят высоту без перекрытия
        assert bottom.top() >= top.bottom() - 1

    def test_hbox_zones_side_by_side(self, qapp):
        panel = make_panel()
        panel.split_area("top", mode="vertical")
        panel.show_field()
        first, second = [
            r for n, r in panel.field.zone_rects().items() if n.startswith("top-")
        ]
        assert first.left() < second.left()

    def test_grid_zones_are_quadrants(self, qapp):
        panel = make_panel()
        panel.split_area("top", mode="table")
        panel.show_field()
        rects = panel.field.zone_rects()
        quads = [r for n, r in rects.items() if n.startswith("top-")]
        assert len(quads) == 4
        xs = sorted({round(r.center().x()) for r in quads})
        ys = sorted({round(r.center().y()) for r in quads})
        assert len(xs) == 2 and len(ys) == 2

    def test_widgets_drawn_in_their_zone(self, qapp):
        panel = make_panel()
        panel.show_field()
        assert panel.field.zone_widgets()["top"] == [MainUIWidgetType.BPM_INFO]


class TestHoverSync:
    def test_field_hover_selects_tree_item(self, qapp):
        panel = make_panel()
        panel.show_field()
        panel.on_zone_hover("bottom")
        current = panel._tree.currentItem()
        assert current is not None
        assert current.data(0, 0x0100) == "bottom"  # Qt.ItemDataRole.UserRole

    def test_tree_hover_highlights_zone(self, qapp):
        panel = make_panel()
        panel.show_field()
        panel.on_tree_hover("bottom")
        assert panel.field.highlighted_zone() == "bottom"

    def test_highlight_cleared_on_exit(self, qapp):
        panel = make_panel()
        panel.show_field()
        panel.on_tree_hover("bottom")
        panel.on_tree_hover(None)
        assert panel.field.highlighted_zone() is None


class TestFieldOps:
    def test_split_via_field_updates_field(self, qapp):
        panel = make_panel()
        panel.show_field()
        panel.split_area("bottom", mode="vertical")
        panel.show_field()  # rebuild
        assert any(n.startswith("bottom-") for n in panel.field.zone_rects())

    def test_scene_menu_provider_gets_zone_name(self, qapp):
        panel = make_panel()
        panel.show_field()
        # провайдер меню: имя зоны по позиции сцены
        rect = panel.field.zone_rects()["bottom"]
        name = panel.field.zone_at(QPointF(rect.center()))
        assert name == "bottom"
