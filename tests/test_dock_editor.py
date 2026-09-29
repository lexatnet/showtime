"""L1: сеттеры свойств раскладки + модельная часть docks (UC8, UC19-UC21)."""

import pytest

from app.lib.component.ui.main.dock_editor import (
    DocksEditorModel,
    ExceptionDockEditor,
)
from app.lib.component.ui.main.overlay_editor import (
    ExceptionOverlayEditor,
    OverlayEditorModel,
)
from app.lib.dto.component.ui.main.config import (
    MainUIAlignment,
    MainUIDockArea,
    MainUIDockPanelConfig,
    MainUIDocksConfig,
    MainUIDockTabConfig,
    MainUIGridAreaConfig,
    MainUIGridLayoutConfig,
    MainUIHBoxLayoutConfig,
    MainUIHDirection,
    MainUILayoutType,
    MainUIVBoxAreaConfig,
    MainUIVBoxLayoutConfig,
    MainUIWidgetConfig,
    MainUIWidgetType,
)
from tests.test_layout_tree import OverlayStub, build_overlay

# ---------------------------------------------------------------------------
# Сеттеры свойств узла раскладки (UC8)
# ---------------------------------------------------------------------------


class TestSetDirection:
    def test_set_hdirection_on_vbox_zone_switches_to_hbox(self):
        model = OverlayEditorModel(build_overlay())
        model.set_direction("top", MainUIHDirection.RIGHT_TO_LEFT)
        top = model._find_area("top").area
        assert isinstance(top.layout, MainUIHBoxLayoutConfig)
        assert top.layout.direction == MainUIHDirection.RIGHT_TO_LEFT

    def test_set_hdirection_keeps_vbox_when_hbox_kind_given(self):
        """direction применяется к лейауту зоны без смены типа раскладки."""
        model = OverlayEditorModel(build_overlay())
        with pytest.raises(ExceptionOverlayEditor):
            # vbox-лейаут не принимает горизонтальный direction
            model.set_direction("top", MainUIHDirection.RIGHT_TO_LEFT, convert=False)


class TestSetAlignment:
    def test_set_alignment_stores_flags(self):
        model = OverlayEditorModel(build_overlay())
        model.set_alignment("top", [MainUIAlignment.H_CENTER])
        top = model._find_area("top").area
        assert top.layout is not None
        assert top.layout.alignment == [MainUIAlignment.H_CENTER]


class TestSetStretch:
    def build_grid_zone_overlay(self):
        layout = MainUIVBoxLayoutConfig(
            areas=[
                MainUIVBoxAreaConfig(
                    name="grid",
                    layout=MainUIGridLayoutConfig(
                        rows=[None, None],
                        columns=[None, None],
                        areas=[
                            MainUIGridAreaConfig(
                                name="a", layout=None, row=0, column=0
                            ),
                        ],
                    ),
                ),
            ]
        )
        return OverlayStub(layout=layout)

    def test_set_stretch_row(self):
        model = OverlayEditorModel(self.build_grid_zone_overlay())
        model.set_stretch("grid", kind="row", index=0, factor=3)
        grid = model._find_area("grid").area.layout
        assert grid.rows[0].stretch_factor == 3

    def test_set_stretch_column(self):
        model = OverlayEditorModel(self.build_grid_zone_overlay())
        model.set_stretch("grid", kind="column", index=1, factor=2)
        grid = model._find_area("grid").area.layout
        assert grid.columns[1].stretch_factor == 2

    def test_set_stretch_pads_sparse_list(self):
        model = OverlayEditorModel(self.build_grid_zone_overlay())
        model.set_stretch("grid", kind="row", index=2, factor=1)
        grid = model._find_area("grid").area.layout
        assert grid.rows[0].row == 0 and grid.rows[1].row == 1
        assert grid.rows[2].stretch_factor == 1

    def test_set_stretch_bad_kind_raises(self):
        model = OverlayEditorModel(self.build_grid_zone_overlay())
        with pytest.raises(ExceptionOverlayEditor):
            model.set_stretch("grid", kind="diagonal", index=0, factor=1)

    def test_set_stretch_non_grid_raises(self):
        model = OverlayEditorModel(build_overlay())
        with pytest.raises(ExceptionOverlayEditor):
            model.set_stretch("top", kind="row", index=0, factor=1)


# ---------------------------------------------------------------------------
# Модельная часть docks (UC19-UC21)
# ---------------------------------------------------------------------------


def make_docks():
    return MainUIDocksConfig(
        panels=[
            MainUIDockPanelConfig(
                id="p1", tabs=[MainUIDockTabConfig(widgets=[MainUIWidgetType.BPM_INFO])]
            ),
            MainUIDockPanelConfig(id="p2", tabs=[]),
        ]
    )


class TestCreatePanel:
    def test_create_panel_appends_with_defaults(self):
        model = DocksEditorModel(make_docks())
        panel = model.create_panel(id="p3", title="Третья", area=MainUIDockArea.LEFT)
        assert panel in model.docks.panels
        assert panel.title == "Третья"
        assert panel.area == MainUIDockArea.LEFT
        assert panel.tabs == []

    def test_duplicate_id_raises(self):
        model = DocksEditorModel(make_docks())
        with pytest.raises(ExceptionDockEditor):
            model.create_panel(id="p1")

    def test_empty_id_raises(self):
        model = DocksEditorModel(make_docks())
        with pytest.raises(ExceptionDockEditor):
            model.create_panel(id="")


class TestTabs:
    def test_add_tab(self):
        model = DocksEditorModel(make_docks())
        model.add_tab("p2", MainUIWidgetType.BEAT_INFO)
        assert model.docks.panels[1].tabs == [
            MainUIDockTabConfig(widgets=[MainUIWidgetType.BEAT_INFO])
        ]

    def test_add_tab_duplicate_in_other_panel_raises(self):
        model = DocksEditorModel(make_docks())
        with pytest.raises(ExceptionDockEditor):
            model.add_tab("p2", MainUIWidgetType.BPM_INFO)  # уже в p1

    def test_add_tab_duplicate_in_overlay_raises(self):
        model = DocksEditorModel(
            make_docks(), overlay=OverlayEditorModel(build_overlay())
        )
        # bpm_info размещён в оверлее (area=top)
        with pytest.raises(ExceptionDockEditor):
            model.add_tab("p2", MainUIWidgetType.BPM_INFO)

    def test_remove_tab(self):
        model = DocksEditorModel(make_docks())
        model.remove_tab("p1", MainUIWidgetType.BPM_INFO)
        assert model.docks.panels[0].tabs == []

    def test_remove_tab_unknown_raises(self):
        model = DocksEditorModel(make_docks())
        with pytest.raises(ExceptionDockEditor):
            model.remove_tab("p2", MainUIWidgetType.BPM_INFO)

    def test_add_to_tab_extends_group(self):
        model = DocksEditorModel(make_docks())
        model.add_tab("p2", MainUIWidgetType.BEAT_INFO)
        model.add_to_tab("p2", 0, MainUIWidgetType.WAVEFORM_INFO)
        assert model.docks.panels[1].tabs == [
            MainUIDockTabConfig(
                widgets=[MainUIWidgetType.BEAT_INFO, MainUIWidgetType.WAVEFORM_INFO]
            )
        ]

    def test_add_to_tab_duplicate_in_group_raises(self):
        model = DocksEditorModel(make_docks())
        model.add_tab("p2", MainUIWidgetType.BEAT_INFO)
        with pytest.raises(ExceptionDockEditor):
            model.add_to_tab("p2", 0, MainUIWidgetType.BEAT_INFO)

    def test_add_to_tab_unknown_tab_index_raises(self):
        model = DocksEditorModel(make_docks())
        with pytest.raises(ExceptionDockEditor):
            model.add_to_tab("p1", 5, MainUIWidgetType.BEAT_INFO)

    def test_remove_tab_from_group_drops_empty_group(self):
        model = DocksEditorModel(make_docks())
        model.add_tab("p1", MainUIWidgetType.BEAT_INFO)
        model.remove_tab("p1", MainUIWidgetType.BPM_INFO)
        assert model.docks.panels[0].tabs == [
            MainUIDockTabConfig(widgets=[MainUIWidgetType.BEAT_INFO])
        ]

    def test_spacer_allowed_in_two_panels(self):
        model = DocksEditorModel(make_docks())
        model.add_tab("p1", MainUIWidgetType.SPACER)
        model.add_tab("p2", MainUIWidgetType.SPACER)


class TestTabWith:
    def test_set_tab_with(self):
        model = DocksEditorModel(make_docks())
        model.set_tab_with("p2", "p1")
        assert model.docks.panels[1].tab_with == "p1"

    def test_tab_with_self_raises(self):
        model = DocksEditorModel(make_docks())
        with pytest.raises(ExceptionDockEditor):
            model.set_tab_with("p2", "p2")

    def test_tab_with_unknown_raises(self):
        model = DocksEditorModel(make_docks())
        with pytest.raises(ExceptionDockEditor):
            model.set_tab_with("p2", "nope")

    def test_tab_with_cycle_raises(self):
        docks = make_docks()
        docks.panels[1].tab_with = "p1"  # p2 -> p1
        model = DocksEditorModel(docks)
        with pytest.raises(ExceptionDockEditor):
            model.set_tab_with("p1", "p2")  # получился бы цикл


class TestDeletePanel:
    def test_delete_panel(self):
        model = DocksEditorModel(make_docks())
        model.delete_panel("p2")
        assert [p.id for p in model.docks.panels] == ["p1"]

    def test_delete_unknown_raises(self):
        model = DocksEditorModel(make_docks())
        with pytest.raises(ExceptionDockEditor):
            model.delete_panel("nope")

    def test_delete_clears_tab_with_referencing_it(self):
        docks = make_docks()
        docks.panels[1].tab_with = "p1"
        model = DocksEditorModel(docks)
        model.delete_panel("p1")
        assert model.docks.panels[0].tab_with is None
