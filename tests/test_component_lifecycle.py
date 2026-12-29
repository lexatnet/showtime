"""Контракт жизненного цикла компонента: хук завершения приложения.

Хост при выходе вызывает ровно один метод — ``on_application_exit()``;
компонент сам решает, что значит «подготовиться к выключению» (остановить
поток, отправить контроллеру stop, сохранить раскладку). Тесты держат
контракт: хук есть у каждого типа из реестра, база не падает, хост
вызывает хук компонента, а audio_stream действительно останавливает
worker-поток.
"""

import json

from app.lib.component.audio_stream.component import AudioStreamComponent
from app.lib.component.base.component import BaseComponent
from app.lib.component.registry import REGISTRY
from app.lib.config.config import Config
from app.lib.dto.component.audio_stream.config import AudioStreamComponentConfig
from app.lib.dto.component.base import BaseComponentConfig
from app.lib.dto.component.beats_stream.timeline.status import Status
from app.lib.dto.component.component_type import ComponentType
from app.lib.host import Host


def test_every_registered_class_declares_exit_hook():
    """У каждого типа из реестра хук резолвится и наследует BaseComponent."""
    missing = []
    for component_type, spec in REGISTRY.items():
        if component_type is ComponentType.CORE:
            continue
        klass = spec.component_class()
        assert issubclass(klass, BaseComponent), component_type
        if not callable(getattr(klass, "on_application_exit", None)):
            missing.append(str(component_type))
    assert missing == []


def test_base_exit_hook_is_noop(qapp):
    """База ничего не делает: stop() — доменная операция компонента."""

    class ProbeComponent(BaseComponent[BaseComponentConfig]):
        """Минимальный компонент без собственной логики завершения."""

        def __init__(self):
            super().__init__(
                None,
                component_config=BaseComponentConfig(
                    type=ComponentType.CORE, name="probe"
                ),
            )

    ProbeComponent().on_application_exit()


def test_host_exit_calls_component_hook(tmp_path, qapp):
    """Host.on_exit не перечисляет возможности — вызывает один хук."""
    (tmp_path / "meta.json").write_text("[]", encoding="utf-8")
    config_path = tmp_path / "showtime-config.json"
    config_path.write_text(
        json.dumps(
            {
                "components": [
                    {
                        "name": "meta",
                        "type": "metadata_json",
                        "path": str(tmp_path / "meta.json"),
                    }
                ],
                "connections": [],
            }
        ),
        encoding="utf-8",
    )
    args = type("Args", (), {"config_file_path": str(config_path)})()
    host = Host(app=qapp, config=Config(args))  # type: ignore[arg-type]

    component = host.components.get_by_name("meta")
    calls: list[str] = []
    component.on_application_exit = lambda: calls.append(component.name)  # type: ignore[method-assign]

    host.on_exit()

    assert calls == ["meta"]


def test_audio_stream_exit_stops_worker(qapp):
    """Хук останавливает поток: thread != None до вызова, None и PAUSED после."""
    component = AudioStreamComponent(
        parent=qapp,
        component_config=AudioStreamComponentConfig(
            type=ComponentType.AUDIO_STREAM, name="audio", source="synth"
        ),
    )
    component.start()
    assert component._thread is not None

    component.on_application_exit()

    assert component._thread is None
    assert component.status is Status.PAUSED
