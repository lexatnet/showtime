"""Мутационная матрица валидации конфига.

Каждый кейс — мутация конфига, которая ДОЛЖНА давать ValidationError с
человекочитаемым путём к ошибке. База — отслеживаемый
``showtime-config.example.json``: состав стабилен и одинаков на любой машине.
Живой пользовательский ``showtime-config.json`` (его в git нет) проверяется
отдельным env_dependent-тестом.

Ожидаемые пути (path_contains) фиксируют требование этапов 1-3 плана
рефакторинга валидации (docs/dev/plan-config-validation-refactoring.md).
"""

import json
from pathlib import Path

import pytest
from marshmallow import ValidationError

from app.lib.config.data import ConfigDataSchema

CONFIG_PATH = "showtime-config.example.json"
LIVE_CONFIG_PATH = "showtime-config.json"

# (название, мутация, ожидаемый фрагмент пути ошибки, реализовано ли сейчас)
MUTATIONS = [
    # --- B: ошибки должны быть ValidationError, а не TypeError/ValueError ---
    ("unknown_top_level_key", lambda d: d.update(componets=d.pop("components")), "componets", True),
    ("component_key_typo", lambda d: d["components"][0].update(paht="/x"), "paht", True),
    ("bad_bpm_type", lambda d: d["components"][2].update(bpm="twenty"), "bpm", True),
    ("unknown_component_type", lambda d: d["components"][0].update(type="slides_source_folderr"), "type", True),
    ("missing_name", lambda d: d["components"][0].pop("name"), "name", True),
    ("missing_metadata_path", lambda d: d["components"][1].pop("path"), "path", True),
    ("missing_slides_source_path", lambda d: d["components"][0].pop("path"), "path", True),
    ("missing_connection_sources", lambda d: d["connections"][0].pop("sources"), "sources", True),
    ("bad_ticks_in_beat_zero", lambda d: d["components"][2].update(ticks_in_beat=0), "ticks_in_beat", True),
    ("unknown_protocol", lambda d: d["connections"][0].update(protocols=["nope"]), "protocols", True),
    ("bad_widget_type", lambda d: d["components"][5]["main_window"]["overlay"]["widgets"][0].update(type="nope"), "type", True),
    # --- A: мусор, который сейчас принимается молча ---
    ("unknown_hook_key", lambda d: d["components"][0].update(hooks={"on_load_x": "a.py"}), "hooks", True),
    ("negative_bpm", lambda d: d["components"][2].update(bpm=-5), "bpm", True),
    ("empty_flow", lambda d: d["components"][2].update(flow=[]), "flow", True),
    ("dangling_flow_ref", lambda d: d["components"][2].update(flow=["nope"]), "flow", True),
    ("dangling_connection_source", lambda d: d["connections"][0].update(sources=["ghost"]), "sources", True),
    ("bad_widget_area", lambda d: d["components"][5]["main_window"]["overlay"]["widgets"][0].update(area="zzz-top"), "area", True),
    ("grid_area_out_of_range", lambda d: d["components"][5]["main_window"]["overlay"]["layout"]["areas"][0].update(row=99), "row", True),
]


def _load_mutation(mutation):
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    mutation(data)
    return ConfigDataSchema().load(data)


@pytest.mark.parametrize(
    "name,mutation,fragment,implemented",
    MUTATIONS,
    ids=[m[0] for m in MUTATIONS],
)
def test_mutation_rejected_with_path(name, mutation, fragment, implemented):
    if not implemented:
        pytest.xfail("валидация ещё не покрывает этот случай (план, этапы 1-3)")
    with pytest.raises(ValidationError) as excinfo:
        _load_mutation(mutation)
    assert fragment in str(excinfo.value.messages)


@pytest.mark.env_dependent  # читает живой showtime-config.json (состав свободен)
def test_valid_config_passes():
    """Живой конфиг валиден и полный: schema-load проходит, число
    компонентов/связей совпадает с самим JSON (не с зашитыми числами —
    состав рабочего конфига меняется от машины к машине).

    Живого конфига может не быть (чистый клон, CI) — тогда тест
    пропускается, а не падает: проверять нечего.
    """
    live = Path(LIVE_CONFIG_PATH)
    if not live.exists():
        pytest.skip(f"живой конфиг {LIVE_CONFIG_PATH} не найден")
    with open(live, "r", encoding="utf-8") as f:
        data = json.load(f)
    cfg = ConfigDataSchema().load(data)
    assert len(cfg.components) == len(data["components"])
    assert len(cfg.connections) == len(data["connections"])


def test_example_config_passes():
    """Отслеживаемый пример конфига валиден и полный.

    Отдельно от живого конфига: пример лежит в git, поэтому проверка
    одинакова на любой машине и ловит поломку схемы/примера, не требуя
    пользовательских файлов.
    """
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    cfg = ConfigDataSchema().load(data)
    assert len(cfg.components) == len(data["components"])
    assert len(cfg.connections) == len(data["connections"])


def test_ui_area_layouts_loaded_as_objects():
    """Регрессия: area.layout должен быть объектом MainUILayoutConfig,
    а не словарём — рантайм делает area_config.layout.debug (areas_layout.py)."""
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    cfg = ConfigDataSchema().load(data)
    ui = next(c for c in cfg.components if type(c).__name__ == "MainUIComponentConfig")
    layout = ui.main_window.overlay.layout

    # верхний grid: у каждой area — объект layout, атрибуты доступны
    for area in layout.areas:
        assert hasattr(area.layout, "debug"), (
            f"area '{area.name}'.layout — не объект: {type(area.layout)}"
        )
        area.layout.debug = False  # именно это делал areas_layout.py:112

    # вложенные layout'ы тоже объекты с областями
    nested = next(a for a in layout.areas if a.name == "top-right")
    assert type(nested.layout).__name__ == "MainUIVBoxLayoutConfig"
    assert nested.layout.nested.alignment is not None
