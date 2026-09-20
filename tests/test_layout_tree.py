"""L1: новые операции ядра раскладки (split, вставка, grid, поддеревья)."""

import pytest

from app.lib.component.ui.main.overlay_editor import (
    ExceptionOverlayEditor,
    OverlayEditorModel,
)
from app.lib.dto.component.ui.main.config import (
    MainUIGridAreaConfig,
    MainUIGridLayoutConfig,
    MainUIHBoxLayoutConfig,
    MainUIVBoxAreaConfig,
    MainUIVBoxLayoutConfig,
    MainUIWidgetConfig,
    MainUIWidgetType,
)


class OverlayStub:
    """Минимальный оверлей-DTO без типа (MainUIOverlayConfigAlias = Any)."""

    def __init__(self, layout, widgets=None):
        self.layout = layout
        self.widgets = widgets or []
        self.display_area = None


def build_overlay():
    """Корень: vbox с зонами top, bottom; bpm_info в top."""
    from app.lib.dto.component.ui.main.config import MainUIVBoxAreaConfig

    layout = MainUIVBoxLayoutConfig(
        areas=[
            MainUIVBoxAreaConfig(name="top", layout=MainUIVBoxLayoutConfig()),
            MainUIVBoxAreaConfig(name="bottom", layout=None),
        ]
    )
    widgets = [MainUIWidgetConfig(type=MainUIWidgetType.BPM_INFO, area="top")]
    return OverlayStub(layout=layout, widgets=widgets)


class TestSplitSection:
    def test_split_horizontal_creates_vbox_with_two_children(self):
        model = OverlayEditorModel(build_overlay())
        model.split_section("bottom", mode="horizontal")
        bottom = model._find_area("bottom").area
        assert isinstance(bottom.layout, MainUIVBoxLayoutConfig)
        names = [a.name for a in bottom.layout.areas]
        assert len(names) == 2
        # автоимена уникальны во всём дереве
        assert len(set(names)) == 2
        assert set(names) == set(model.area_names()) - {"top", "bottom"}

    def test_split_vertical_creates_hbox_with_two_children(self):
        model = OverlayEditorModel(build_overlay())
        model.split_section("bottom", mode="vertical")
        bottom = model._find_area("bottom").area
        assert isinstance(bottom.layout, MainUIHBoxLayoutConfig)
        assert len(bottom.layout.areas) == 2

    def test_split_table_creates_grid_2x2(self):
        model = OverlayEditorModel(build_overlay())
        model.split_section("bottom", mode="table")
        bottom = model._find_area("bottom").area
        assert isinstance(bottom.layout, MainUIGridLayoutConfig)
        coords = {(a.row, a.column) for a in bottom.layout.areas}
        assert coords == {(0, 0), (0, 1), (1, 0), (1, 1)}
        assert all(isinstance(a, MainUIGridAreaConfig) for a in bottom.layout.areas)

    def test_split_moves_widgets_of_split_zone_into_first_child(self):
        model = OverlayEditorModel(build_overlay())
        model.split_section("top", mode="vertical")
        widget = model.find_widget(MainUIWidgetType.BPM_INFO)
        first_child = model._find_area("top").area.layout.areas[0].name
        assert widget.area == first_child

    def test_split_unknown_area_raises(self):
        model = OverlayEditorModel(build_overlay())
        with pytest.raises(ExceptionOverlayEditor):
            model.split_section("nope", mode="horizontal")

    def test_split_bad_mode_raises(self):
        model = OverlayEditorModel(build_overlay())
        with pytest.raises(ExceptionOverlayEditor):
            model.split_section("bottom", mode="diagonal")

    def test_split_auto_names_are_unique_across_tree(self):
        model = OverlayEditorModel(build_overlay())
        model.split_section("top", mode="vertical")
        model.split_section("bottom", mode="vertical")
        names = model.area_names()
        assert len(names) == len(set(names))


class TestInsertSection:
    def test_insert_after_creates_sibling_after_target(self):
        model = OverlayEditorModel(build_overlay())
        model.insert_section("top", position="after")
        root_areas = model.overlay.layout.areas
        assert [a.name for a in root_areas] == [
            "top",
            model.overlay.layout.areas[1].name,
            "bottom",
        ]

    def test_insert_before_creates_sibling_before_target(self):
        model = OverlayEditorModel(build_overlay())
        model.insert_section("top", position="before")
        root_areas = model.overlay.layout.areas
        assert [a.name for a in root_areas] == [root_areas[0].name, "top", "bottom"]

    def test_insert_rejects_bad_position(self):
        model = OverlayEditorModel(build_overlay())
        with pytest.raises(ExceptionOverlayEditor):
            model.insert_section("top", position="middle")

    def test_inserted_section_is_placeable(self):
        model = OverlayEditorModel(build_overlay())
        model.insert_section("top", position="after")
        new_name = model.overlay.layout.areas[1].name
        assert new_name in model.area_names()
        model.add_widget(MainUIWidgetType.BEAT_INFO, new_name)
        assert model.find_widget(MainUIWidgetType.BEAT_INFO).area == new_name


class TestGridOps:
    def build_grid_overlay(self):
        from app.lib.dto.component.ui.main.config import MainUIGridLayoutConfig

        layout = MainUIGridLayoutConfig(
            rows=[None, None],
            columns=[None, None],
            areas=[
                MainUIGridAreaConfig(name="a", layout=None, row=0, column=0),
                MainUIGridAreaConfig(name="b", layout=None, row=0, column=1),
                MainUIGridAreaConfig(name="c", layout=None, row=1, column=0),
                MainUIGridAreaConfig(name="d", layout=None, row=1, column=1),
            ],
        )
        widgets = [MainUIWidgetConfig(type=MainUIWidgetType.BPM_INFO, area="d")]
        return OverlayStub(layout=layout, widgets=widgets)

    def test_add_grid_row_after_shifts_rows(self):
        model = OverlayEditorModel(self.build_grid_overlay())
        model.add_grid_row("a")  # после строки 0
        by_name = {a.name: a for a in model.overlay.layout.areas}
        assert by_name["a"].row == 0 and by_name["b"].row == 0
        assert by_name["c"].row == 2 and by_name["d"].row == 2
        # в новой строке появилась зона (row=1)
        new = [a for a in model.overlay.layout.areas if a.row == 1]
        assert len(new) == 1 and new[0].name in model.area_names()

    def test_add_grid_column_after_shifts_columns(self):
        model = OverlayEditorModel(self.build_grid_overlay())
        model.add_grid_column("a")  # после столбца 0
        by_name = {a.name: a for a in model.overlay.layout.areas}
        assert by_name["a"].column == 0 and by_name["c"].column == 0
        assert by_name["b"].column == 2 and by_name["d"].column == 2
        new = [a for a in model.overlay.layout.areas if a.column == 1]
        assert len(new) == 1

    def test_add_grid_row_to_non_grid_raises(self):
        model = OverlayEditorModel(build_overlay())
        with pytest.raises(ExceptionOverlayEditor):
            model.add_grid_row("top")


class TestRemoveSubtree:
    def build_nested_overlay(self):
        layout = MainUIVBoxLayoutConfig(
            areas=[
                MainUIVBoxAreaConfig(
                    name="top",
                    layout=MainUIVBoxLayoutConfig(
                        areas=[
                            MainUIVBoxAreaConfig(name="inner1", layout=None),
                            MainUIVBoxAreaConfig(name="inner2", layout=None),
                        ]
                    ),
                ),
                MainUIVBoxAreaConfig(name="bottom", layout=None),
            ]
        )
        widgets = [
            MainUIWidgetConfig(type=MainUIWidgetType.BPM_INFO, area="inner1"),
            MainUIWidgetConfig(type=MainUIWidgetType.BEAT_INFO, area="bottom"),
        ]
        return OverlayStub(layout=layout, widgets=widgets)

    def test_subtree_names_returns_nested(self):
        model = OverlayEditorModel(self.build_nested_overlay())
        assert sorted(model.subtree_names("top")) == ["inner1", "inner2", "top"]

    def test_remove_subtree_removes_widgets_and_returns_them(self):
        model = OverlayEditorModel(self.build_nested_overlay())
        removed = model.remove_subtree("top")
        assert removed == [MainUIWidgetType.BPM_INFO]
        assert model.area_names() == ["bottom"]
        assert [w.type for w in model.overlay.widgets] == [MainUIWidgetType.BEAT_INFO]

    def test_remove_subtree_unknown_raises(self):
        model = OverlayEditorModel(self.build_nested_overlay())
        with pytest.raises(ExceptionOverlayEditor):
            model.remove_subtree("nope")


class TestUniqueAutoName:
    def test_unique_name_avoids_existing(self):
        model = OverlayEditorModel(build_overlay())
        assert model._unique_name("top") == "top-2"
        assert model._unique_name("free") == "free"


class TestSubtreeTransfer:
    """extract_subtree / insert_subtree — перенос кусков дерева (UC12)."""

    def build_nested(self):
        from app.lib.dto.component.ui.main.config import MainUIVBoxAreaConfig

        layout = MainUIVBoxLayoutConfig(
            areas=[
                MainUIVBoxAreaConfig(
                    name="top",
                    layout=MainUIVBoxLayoutConfig(
                        areas=[MainUIVBoxAreaConfig(name="inner", layout=None)]
                    ),
                ),
                MainUIVBoxAreaConfig(name="bottom", layout=None),
            ]
        )
        widgets = [
            MainUIWidgetConfig(type=MainUIWidgetType.BPM_INFO, area="top"),
            MainUIWidgetConfig(type=MainUIWidgetType.BEAT_INFO, area="inner"),
        ]
        return OverlayStub(layout=layout, widgets=widgets)

    def test_extract_returns_copy_and_widgets(self):
        model = OverlayEditorModel(self.build_nested())
        area, widgets = model.extract_subtree("top")
        assert area.name == "top"
        assert (MainUIWidgetType.BPM_INFO, "top") in widgets
        assert (MainUIWidgetType.BEAT_INFO, "inner") in widgets
        # поддерево удалено из дерева
        assert model.area_names() == ["bottom"]
        assert model.overlay.widgets == []

    def test_insert_restores_structure_with_renamed_root(self):
        model = OverlayEditorModel(self.build_nested())
        area, widgets = model.extract_subtree("top")
        # создадим коллизию: новая зона top
        model.insert_section("bottom", position="before")
        new_top = model.overlay.layout.areas[0].name
        model.rename_section(new_top, "top")
        new_name = model.insert_subtree("bottom", area, widgets)
        assert new_name != "top"
        names = model.area_names()
        assert len(names) == len(set(names))
        # виджеты вернулись: bpm_info на корень копии, beat_info на inner
        places = {w.type: w.area for w in model.overlay.widgets}
        assert places[MainUIWidgetType.BPM_INFO] == new_name
        assert places[MainUIWidgetType.BEAT_INFO] == "inner"

    def test_insert_into_grid_places_right_of_target(self):
        from app.lib.dto.component.ui.main.config import (
            MainUIGridAreaConfig,
            MainUIGridLayoutConfig,
            MainUIVBoxAreaConfig,
        )

        layout = MainUIGridLayoutConfig(
            rows=[None, None],
            columns=[None, None],
            areas=[
                MainUIGridAreaConfig(name="a", layout=None, row=0, column=0),
                MainUIGridAreaConfig(name="b", layout=None, row=0, column=1),
                MainUIGridAreaConfig(name="c", layout=None, row=1, column=0),
                MainUIGridAreaConfig(name="d", layout=None, row=1, column=1),
            ],
        )
        model = OverlayEditorModel(OverlayStub(layout=layout))
        donor = OverlayEditorModel(self.build_nested())
        area, widgets = donor.extract_subtree("top")
        new_name = model.insert_subtree("a", area, widgets)
        by_name = {c.name: c for c in layout.areas}
        assert by_name[new_name].row == 0
        assert by_name[new_name].column == 1
        assert by_name["b"].column == 2
        assert by_name["d"].column == 2
