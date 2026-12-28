"""Единый реестр компонентов: каждый тип описан целиком.

Тест перечисляет ``ComponentType`` (а не элементы реестра), поэтому новый
тип без записи в реестр падает здесь с его именем — карты приложения
(классы, схемы, поля формы, union конфигов, роли протоколов) разъехаться
молча не могут.
"""

import typing

import pytest

from app.lib.channel.roles import PROTOCOL_ROLES
from app.lib.component.base.component import BaseComponent
from app.lib.component.registry import FIELD_SPECS, REGISTRY, FieldSpec
from app.lib.config.component.base.schema import BaseComponentConfigSchema
from app.lib.dto.component import ComponentConfig
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.core import CoreComponentConfig

#: CORE — синтетический тип для тестов (у него нет компонента и схемы)
REAL_TYPES = [t for t in ComponentType if t != ComponentType.CORE]


def test_registry_covers_every_component_type():
    assert set(REGISTRY) == set(REAL_TYPES), (
        "registry mismatch: missing="
        f"{sorted(set(REAL_TYPES) - set(REGISTRY), key=str)}, "
        f"extra={sorted(set(REGISTRY) - set(REAL_TYPES), key=str)}"
    )


@pytest.mark.parametrize("component_type", REAL_TYPES, ids=lambda t: t.value)
def test_spec_is_complete(component_type):
    """Класс, схема, поля формы и тип конфига есть у каждого типа."""
    spec = REGISTRY[component_type]

    component_class = spec.component_class()
    assert isinstance(component_class, type), spec.component_ref
    assert issubclass(component_class, BaseComponent), spec.component_ref

    assert issubclass(spec.config_schema, BaseComponentConfigSchema)
    assert isinstance(spec.config_schema(), BaseComponentConfigSchema)

    assert isinstance(spec.form_specs, tuple)
    for field_spec in spec.form_specs:
        assert isinstance(field_spec, FieldSpec)


@pytest.mark.parametrize("component_type", REAL_TYPES, ids=lambda t: t.value)
def test_config_class_in_union(component_type):
    """Класс конфига каждого типа входит в union ComponentConfig."""
    union_members = set(typing.get_args(ComponentConfig))
    spec = REGISTRY[component_type]
    assert spec.config_class in union_members, (
        f"{component_type.value}: {spec.config_class.__name__} missing from "
        f"ComponentConfig union"
    )


def test_union_has_no_stale_members():
    """В union нет конфигов, которых не знает реестр (кроме синтетического CORE)."""
    union_members = set(typing.get_args(ComponentConfig))
    registry_classes = {spec.config_class for spec in REGISTRY.values()}
    assert union_members == registry_classes | {CoreComponentConfig}, (
        f"extra={sorted(union_members - registry_classes, key=str)}, "
        f"missing={sorted(registry_classes - union_members, key=str)}"
    )


def test_field_specs_view_matches_registry():
    """Представление FIELD_SPECS для редактора — те же типы и те же поля."""
    assert set(FIELD_SPECS) == {t.value for t in REAL_TYPES}
    for component_type in REAL_TYPES:
        assert FIELD_SPECS[component_type.value] == list(
            REGISTRY[component_type].form_specs
        )


def test_roles_map_covers_registry_types():
    """Роли протоколов описаны ровно для типов реестра (плюс HOST-исключение)."""
    assert set(PROTOCOL_ROLES) == set(REAL_TYPES), (
        f"roles-only={sorted(set(PROTOCOL_ROLES) - set(REAL_TYPES), key=str)}, "
        f"registry-only={sorted(set(REAL_TYPES) - set(PROTOCOL_ROLES), key=str)}"
    )
