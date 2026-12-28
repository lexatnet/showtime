"""Единый реестр типов компонентов приложения.

До этого модуля тип компонента жил в трёх независимых картах (класс в
``host/components.py``, схема конфига в ``config/component/schema.py``,
поля формы в ``ui/config_editor/component_form.py``), и одна из них уже
разъехалась: в union ``ComponentConfig`` не было двух типов. Теперь все
данные о типе собраны здесь, а остальные карты строятся из реестра.

Класс компонента задаётся строковой ссылкой, а не импортом: реестр читают
и слои без Qt (схема конфига), а компоненты тянут PySide6 и импортируют
конфиг — прямой импорт дал бы цикл ``data -> component.schema -> registry``
-> ``ui.main_window -> data``. Ссылка резолвится в методе
``ComponentSpec.component_class()``, когда компоненты действительно нужны.

Инварианты держит ``tests/test_component_registry.py``: каждый член
``ComponentType`` описан в реестре, union ``ComponentConfig`` покрывает
все конфиги реестра, карта ролей говорит про те же типы.
"""

from dataclasses import dataclass
from importlib import import_module
from typing import TYPE_CHECKING, Any, Optional, cast

from app.lib.config.component.audio_stream.base.schema import (
    AudioStreamComponentConfigSchema,
)
from app.lib.config.component.beats_stream.timeline.schema import (
    TimelineComponentConfigSchema,
)
from app.lib.config.component.metadata.json.schema import (
    JsonMetadataComponentConfigSchema,
)
from app.lib.config.component.monitor.logger.schema import (
    LoggerMonitorComponentConfigSchema,
)
from app.lib.config.component.slides_source.folder.schema import (
    FolderSlidesSourceComponentConfigSchema,
)
from app.lib.config.component.slides_stream.base.schema import (
    BaseSlidesStreamComponentConfigSchema,
)
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.dto.component.beats_stream.timeline.config import (
    TimelineBeatsStreamComponentConfig,
)
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.metadata.json.config import JsonMetadataComponentConfig
from app.lib.dto.component.monitor.logger.config import (
    LoggerMonitorComponentConfig,
)
from app.lib.dto.component.slides_source.folder.config import (
    FolderSlidesSourceComponentConfig,
)
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.component.ui.main.config import MainUIComponentConfig

if TYPE_CHECKING:
    from app.lib.component.base.component import BaseComponent
    from app.lib.config.component.base.schema import BaseComponentConfigSchema


@dataclass
class FieldSpec:
    """Декларация редактируемого поля компонента (форма конфиг-редактора)."""

    key: str
    # "str" | "int" | "float" | "bool" | "strlist" | "path" | "choice"
    # | "device" | "sync_offset"
    kind: str
    label: str
    default: Any = None
    # для kind="path": режим диалога ("dir"|"file") и фильтр имён файлов
    path_mode: str = "file"
    path_filter: str = ""
    # для kind="choice": [(value, label)]
    choices: Optional[list[tuple[str, str]]] = None
    # для kind="strlist": пустое поле сохранять как None, а не как []
    empty_as_none: bool = False


@dataclass(frozen=True)
class ComponentSpec:
    """Всё, что приложение знает о типе компонента, в одном месте."""

    #: marshmallow-схема конфига компонента (load/dump)
    config_schema: type["BaseComponentConfigSchema"]
    #: класс DTO-конфига (член union ``ComponentConfig``)
    config_class: type
    #: поля, которые редактируются формой, а не JSON-секцией
    form_specs: tuple[FieldSpec, ...]
    #: "модуль:атрибут" класса компонента; резолвится лениво
    component_ref: str

    def component_class(self) -> "type[BaseComponent[Any]]":
        """Класс компонента (импорт по строковой ссылке в момент вызова)."""
        module_name, _, attr = self.component_ref.partition(":")
        module = import_module(module_name)
        component_class = getattr(module, attr)
        return cast("type[BaseComponent[Any]]", component_class)


REGISTRY: dict[ComponentType, ComponentSpec] = {
    ComponentType.SLIDES_SOURCE_FOLDER: ComponentSpec(
        config_schema=FolderSlidesSourceComponentConfigSchema,
        config_class=FolderSlidesSourceComponentConfig,
        form_specs=(
            FieldSpec("path", "path", "Slides folder", path_mode="dir"),
            FieldSpec("slides_extensions", "strlist", "Extensions (space-separated)"),
        ),
        component_ref="app.lib.component.slides_source:FolderSlidesSourceComponent",
    ),
    ComponentType.METADATA_JSON: ComponentSpec(
        config_schema=JsonMetadataComponentConfigSchema,
        config_class=JsonMetadataComponentConfig,
        form_specs=(
            FieldSpec(
                "path",
                "path",
                "Metadata JSON path",
                path_filter="JSON (*.json)",
            ),
        ),
        component_ref="app.lib.component.metadata:JsonMetadataComponent",
    ),
    ComponentType.BEATS_STREAM_TIMELINE: ComponentSpec(
        config_schema=TimelineComponentConfigSchema,
        config_class=TimelineBeatsStreamComponentConfig,
        form_specs=(
            FieldSpec("bpm", "float", "BPM", default=120.0),
            FieldSpec("ticks_in_beat", "int", "Ticks per beat", default=10),
            FieldSpec(
                "audio_sync",
                "choice",
                "Audio sync",
                default="off",
                choices=[
                    ("off", "Off — timeline tempo only"),
                    ("tempo", "Tempo — measured BPM, no phase"),
                    ("phase", "Phase — measured tempo and phase"),
                ],
            ),
            FieldSpec("sync_offset_ms", "sync_offset", "Sync offset", default=0.0),
        ),
        component_ref=("app.lib.component.beats_stream:TimelineBeatsStreamComponent"),
    ),
    ComponentType.AUDIO_STREAM: ComponentSpec(
        config_schema=AudioStreamComponentConfigSchema,
        config_class=AudioStreamComponentConfig,
        form_specs=(
            FieldSpec(
                "source",
                "choice",
                "Capture source",
                default="synth",
                choices=[
                    ("synth", "Synthetic click (test)"),
                    ("pulse", "System audio (PulseAudio)"),
                    ("wasapi", "System audio (WASAPI loopback)"),
                ],
            ),
            FieldSpec("device", "device", "Capture device"),
            FieldSpec("sensitivity", "float", "Sensitivity", default=1.0),
            FieldSpec("beats_per_pattern", "int", "Beats per pattern", default=4),
            FieldSpec("sample_rate", "int", "Sample rate", default=44100),
            FieldSpec("synth_bpm", "float", "Synth BPM", default=120.0),
            FieldSpec("follow_bpm", "bool", "Follow measured BPM", default=False),
        ),
        component_ref="app.lib.component.audio_stream:AudioStreamComponent",
    ),
    ComponentType.SLIDES_STREAM: ComponentSpec(
        config_schema=BaseSlidesStreamComponentConfigSchema,
        config_class=BaseSlidesStreamComponentConfig,
        form_specs=(
            FieldSpec(
                "react_to",
                "strlist",
                "React to sources (empty = all)",
                empty_as_none=True,
            ),
        ),
        component_ref="app.lib.component.slides_stream:BaseSlidesStreamComponent",
    ),
    ComponentType.UI_MAIN: ComponentSpec(
        config_schema=MainUIComponentConfigSchema,
        config_class=MainUIComponentConfig,
        form_specs=(),
        component_ref="app.lib.component.ui:MainUIComponent",
    ),
    ComponentType.MONITOR_LOGGER: ComponentSpec(
        config_schema=LoggerMonitorComponentConfigSchema,
        config_class=LoggerMonitorComponentConfig,
        form_specs=(),
        component_ref="app.lib.component.monitor:LoggerMonitorComponent",
    ),
}

#: Поля формы по строковому имени типа — представление реестра для редактора.
FIELD_SPECS: dict[str, list[FieldSpec]] = {
    component_type.value: list(spec.form_specs)
    for component_type, spec in REGISTRY.items()
}


__all__ = [
    "ComponentSpec",
    "FIELD_SPECS",
    "FieldSpec",
    "REGISTRY",
]
