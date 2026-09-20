"""Валидатор ui-виджетов: вложенные зоны легитимны (L2b, юзкейс UC4/UC7)."""

import pytest

from app.lib.config.data import ConfigDataSchema


def make_config(widget_area: str):
    """ui_main с widget во вложенной зоне nested (внутри root)."""
    return {
        "components": [
            {
                "type": "ui_main",
                "name": "main-ui",
                "main_window": {
                    "overlay": {
                        "layout": {
                            "type": "vbox",
                            "areas": [
                                {
                                    "name": "root",
                                    "layout": {
                                        "type": "vbox",
                                        "areas": [{"name": "nested"}],
                                    },
                                }
                            ],
                        },
                        "widgets": [{"type": "bpm_info", "area": widget_area}],
                    },
                    "docks": {"overlay_visible": True},
                },
            }
        ],
        "connections": [],
    }


def test_widget_in_nested_area_is_valid():
    errors = None
    try:
        ConfigDataSchema().load(make_config("nested"))
    except Exception as error:  # pylint: disable=broad-exception-caught
        errors = str(error)
    assert errors is None, errors


def test_widget_in_unknown_area_still_rejected():
    from marshmallow import ValidationError

    with pytest.raises(ValidationError):
        ConfigDataSchema().load(make_config("no-such-area"))


def test_grid_area_row_out_of_bounds_rejected():
    from marshmallow import ValidationError

    config = make_config("root")
    grid = {
        "type": "grid",
        "rows": [{"row": 0, "stretch_factor": 1}],
        "columns": [{"column": 0, "stretch_factor": 1}],
        "areas": [{"name": "g0", "row": 0, "column": 0}],
    }
    config["components"][0]["main_window"]["overlay"]["layout"] = {
        "type": "vbox",
        "areas": [{"name": "root", "layout": grid}],
    }
    # клетка вне сетки (row=1, а строка одна)
    grid["areas"].append({"name": "g1", "row": 5, "column": 0})
    with pytest.raises(ValidationError):
        ConfigDataSchema().load(config)
