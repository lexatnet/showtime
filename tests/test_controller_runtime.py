"""Рантайм доверенного контроллера ``slides_stream``.

Проверяется то, что не требует приложения (загрузка по политике кода,
диспетчер событий, фасад на двойнике компонента) и то, что требует —
движение слайдов на бите, ручной показ, счётчик сбоев, metadata/stop.
"""

import logging
from fractions import Fraction
from pathlib import Path

import pytest
from marshmallow import ValidationError

from app.lib.channel.connection_role import ConnectionRole
from app.lib.channel.metadata_control import GetMetadataResponse
from app.lib.channel.slides_stream import SlidesStreamChannel
from app.lib.channel.slides_stream_control import (
    SlidesStreamControlAction,
    SlidesStreamControlActionData,
    SlidesStreamControlChannel,
)
from app.lib.code_policy import CodePolicy
from app.lib.component.base import BaseComponentLoggerAdapter
from app.lib.component.slides_stream.base.component import BaseSlidesStreamComponent
from app.lib.component.slides_stream.base.controller_runtime import (
    EVENT_NAMES,
    ControllerRuntime,
    _PredictionCollector,
    load_controller,
)
from app.lib.component.slides_stream.base.history import ShowHistory, ShowRecord
from app.lib.component.slides_stream.base.metadata_cache import SlideMetadataCache
from app.lib.component.slides_stream.base.playlist import Playlist
from app.lib.config.bundle import load_bundle
from app.lib.config.component.schema import ComponentConfigSchema
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.component_type import ComponentType
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTROLLER_EXAMPLE = REPO_ROOT / "examples" / "bundle-controller"

ALLOW = CodePolicy(reason="test allow")
DENY_FILES = CodePolicy(allow_files=False, allow_scripts=True, reason="consent declined")
NO_SCRIPTS = CodePolicy(allow_files=False, allow_scripts=False, reason="--no-scripts")


# --- двойники ---------------------------------------------------------------


class FakeComponent:
    """Двойник компонента для фасада: плейлист, история, метаданные."""

    def __init__(self, slides: list[Slide] | None = None) -> None:
        self.playlist = Playlist()
        if slides:
            self.playlist.slides = slides
        self.history = ShowHistory()
        self.metadata_cache = SlideMetadataCache()
        self.emitted: list[str | None] = []

    def set_next_slide(self) -> None:
        self.playlist.next()

    def set_previous_slide(self) -> None:
        self.playlist.previous()

    def set_current_slide(self, index: int) -> None:
        self.playlist.set_current(index)

    def emit_current_slide(self, trigger: str | None = None) -> None:
        self.emitted.append(trigger)
        if self.playlist.current is not None:
            record = ShowRecord(
                path=self.playlist.current.path,
                index=self.playlist.current_index,
                t_ns=1,
                trigger=trigger or "init",
            )
            self.history.record(record)
            if (trigger or "init") in ("beat", "manual"):
                self.history.commit(record.path)


class FakeLogger(logging.LoggerAdapter):
    """Логгер-двойник: собирает отформатированные сообщения."""

    def __init__(self):
        super().__init__(logging.getLogger("test-controller"), {})
        self.messages: list[str] = []

    def _collect(self, msg, args):
        self.messages.append(msg % args if args else msg)

    def info(self, msg, *args, **kwargs):
        self._collect(msg, args)

    def warning(self, msg, *args, **kwargs):
        self._collect(msg, args)

    def error(self, msg, *args, **kwargs):
        self._collect(msg, args)

    def exception(self, msg, *args, **kwargs):
        self._collect(msg, args)


def make_slides(count: int = 4) -> list[Slide]:
    return [Slide(path=f"/lib/s{index:02d}.png") for index in range(count)]


def write_controller(tmp_path: Path, source: str, name: str = "controller.py") -> str:
    path = tmp_path / name
    path.write_text(source, encoding="utf-8")
    return str(path)


def make_beat(t_ns: int = 1_000_000) -> Beat:
    return Beat(
        pattern_id="p1",
        pattern_name="rock",
        pattern_part=PatternPart(Fraction(1, 2)),
        pattern_accent=PatternAccent(Fraction(1, 2)),
        source="test-timeline",
        origin=BeatOrigin.TIMELINE,
        t_ns=t_ns,
    )


def next_action() -> SlidesStreamControlActionData:
    return SlidesStreamControlActionData(action=SlidesStreamControlAction.NEXT_SLIDE)


# --- схема конфига ----------------------------------------------------------


def test_schema_accepts_controller_string():
    cfg = ComponentConfigSchema().load(
        {
            "type": "slides_stream",
            "name": "stream",
            "hooks": {},
            "controller": "controller.py",
        }
    )
    assert isinstance(cfg, BaseSlidesStreamComponentConfig)
    assert cfg.controller == "controller.py"


def test_schema_normalizes_controller_object():
    cfg = ComponentConfigSchema().load(
        {
            "type": "slides_stream",
            "name": "stream",
            "hooks": {},
            "controller": {"path": "controller.py"},
        }
    )
    assert cfg.controller == "controller.py"


def test_schema_rejects_controller_object_extra_keys():
    with pytest.raises(ValidationError) as error:
        ComponentConfigSchema().load(
            {
                "type": "slides_stream",
                "name": "stream",
                "hooks": {},
                "controller": {"path": "controller.py", "extra": 1},
            }
        )
    assert "controller must be a path string" in str(error.value)


def test_controller_conflicts_with_queue():
    with pytest.raises(ValidationError) as error:
        ComponentConfigSchema().load(
            {
                "type": "slides_stream",
                "name": "stream",
                "hooks": {},
                "controller": "controller.py",
                "queue": {"topics": {"all": {}}},
            }
        )
    assert "controller is incompatible with queue" in str(error.value)


@pytest.mark.parametrize("hook", ["on_recept_beat", "on_prediction"])
def test_controller_conflicts_with_selection_hooks(hook):
    with pytest.raises(ValidationError) as error:
        ComponentConfigSchema().load(
            {
                "type": "slides_stream",
                "name": "stream",
                "hooks": {hook: "log(1)"},
                "controller": "controller.py",
            }
        )
    assert "controller is incompatible with selection hooks" in str(error.value)


def test_controller_allows_observing_hook():
    cfg = ComponentConfigSchema().load(
        {
            "type": "slides_stream",
            "name": "stream",
            "hooks": {"on_after_metadata_loaded": "log(1)"},
            "controller": "controller.py",
        }
    )
    assert cfg.controller == "controller.py"


# --- загрузка по политике кода ---------------------------------------------


def test_loader_requires_consent(tmp_path):
    source = write_controller(tmp_path, "class Controller:\n    pass\n")
    logger = FakeLogger()
    runtime = load_controller(source, policy=DENY_FILES, component=FakeComponent(), logger=logger)
    assert runtime is None
    assert any("controller skipped by code policy" in message for message in logger.messages)


def test_loader_no_scripts(tmp_path):
    source = write_controller(tmp_path, "class Controller:\n    pass\n")
    logger = FakeLogger()
    runtime = load_controller(source, policy=NO_SCRIPTS, component=FakeComponent(), logger=logger)
    assert runtime is None


def test_loader_missing_file(tmp_path):
    logger = FakeLogger()
    runtime = load_controller(
        str(tmp_path / "absent.py"), policy=ALLOW, component=FakeComponent(), logger=logger
    )
    assert runtime is None
    assert any("does not exist" in message for message in logger.messages)


def test_loader_missing_controller_class(tmp_path):
    source = write_controller(tmp_path, "VALUE = 1\n")
    logger = FakeLogger()
    runtime = load_controller(source, policy=ALLOW, component=FakeComponent(), logger=logger)
    assert runtime is None
    assert any("does not define class Controller" in message for message in logger.messages)


def test_loader_broken_import(tmp_path):
    source = write_controller(tmp_path, "raise RuntimeError('boom')\n")
    logger = FakeLogger()
    runtime = load_controller(source, policy=ALLOW, component=FakeComponent(), logger=logger)
    assert runtime is None
    assert any("controller import failed" in message for message in logger.messages)


def test_loader_instantiates_with_facade(tmp_path):
    source = write_controller(
        tmp_path,
        "class Controller:\n    def __init__(self, api):\n        self.api = api\n",
    )
    runtime = load_controller(
        source, policy=ALLOW, component=FakeComponent(make_slides()), logger=FakeLogger()
    )
    assert isinstance(runtime, ControllerRuntime)
    assert runtime.controller.api is runtime.api
    assert [slide.path for slide in runtime.api.library()] == [
        "/lib/s00.png",
        "/lib/s01.png",
        "/lib/s02.png",
        "/lib/s03.png",
    ]


def test_loader_constructor_failure_is_not_fatal(tmp_path):
    source = write_controller(
        tmp_path,
        "class Controller:\n"
        "    def __init__(self, api):\n"
        "        raise RuntimeError('bad controller')\n",
    )
    runtime = load_controller(source, policy=ALLOW, component=FakeComponent(), logger=FakeLogger())
    assert runtime is None


# --- диспетчер событий ------------------------------------------------------


class RecordingController:
    """Контроллер-двойник: пишет события и умеет падать по требованию."""

    def __init__(self, api=None):
        self.api = api
        self.events: list[tuple[str, object]] = []
        self.fail_on: str | None = None

    def _record(self, event: str, payload) -> None:
        if event == self.fail_on:
            raise RuntimeError(f"boom in {event}")
        self.events.append((event, payload))

    def on_start(self, api):
        self._record("start", None)

    def on_beat(self, api, beat):
        self._record("beat", beat.t_ns)

    def on_slide_shown(self, api, record):
        self._record("slide_shown", record.path)

    def on_manual(self, api, record):
        self._record("manual", record.trigger)

    def on_prediction(self, api, slides):
        self._record("prediction", [slide.path for slide in slides])

    def on_metadata_loaded(self, api):
        self._record("metadata_loaded", None)

    def on_stop(self, api):
        self._record("stop", None)


def test_dispatch_missing_handlers_is_noop():
    runtime = ControllerRuntime(
        controller=object(), component=FakeComponent(), logger=FakeLogger(), source="x"
    )
    for event in EVENT_NAMES:
        runtime.dispatch(event)
    assert runtime.failures == 0
    assert runtime.last_error is None


def test_dispatch_exception_counts_and_logs():
    controller = RecordingController()
    controller.fail_on = "beat"
    logger = FakeLogger()
    runtime = ControllerRuntime(
        controller=controller, component=FakeComponent(), logger=logger, source="x"
    )
    runtime.dispatch("beat", make_beat())
    assert runtime.failures == 1
    assert runtime.last_error is not None and "boom in beat" in runtime.last_error
    assert any("controller handler on_beat failed" in message for message in logger.messages)
    # показ продолжается: следующее событие обслуживается
    runtime.dispatch("metadata_loaded")
    assert controller.events == [("metadata_loaded", None)]
    assert runtime.failures == 1


def test_stop_event_once():
    controller = RecordingController()
    runtime = ControllerRuntime(
        controller=controller, component=FakeComponent(), logger=FakeLogger(), source="x"
    )
    runtime.dispatch_stop()
    runtime.dispatch_stop()
    assert controller.events == [("stop", None)]


# --- фасад API --------------------------------------------------------------


def test_facade_navigation_and_facts():
    component = FakeComponent(make_slides(3))
    runtime = ControllerRuntime(
        controller=RecordingController(), component=component, logger=FakeLogger(), source="x"
    )
    api = runtime.api

    assert api.current_index() == 0
    api.next()
    assert api.current_index() == 1
    api.previous()
    assert api.current_index() == 0
    assert api.set_current("/lib/s02.png") is True
    assert api.current() is not None and api.current().path == "/lib/s02.png"
    assert api.set_current("/lib/absent.png") is False

    api.show()
    assert component.emitted == [None]
    api.show("manual")
    assert component.emitted == [None, "manual"]
    assert api.fact("shown_total") == 2
    assert api.fact("history_length") == 1
    assert api.fact("library_count") == 3
    assert api.fact("unknown") is None
    assert [record["trigger"] for record in api.recent_shows(5)] == ["init", "manual"]
    assert api.recent_shows(-1) == []


def test_facade_metadata_and_log():
    component = FakeComponent(make_slides(2))
    component.metadata_cache.set([Metadata(id="/lib/s00.png", tags=["promo"], rate=3)])
    logger = FakeLogger()
    runtime = ControllerRuntime(
        controller=RecordingController(), component=component, logger=logger, source="x"
    )
    metadata = runtime.api.metadata()
    assert metadata["/lib/s00.png"].tags == ["promo"]
    runtime.api.log({"shows": 1})
    assert any("shows" in message for message in logger.messages)


def test_predict_deduplicates_and_resets():
    runtime = ControllerRuntime(
        controller=RecordingController(),
        component=FakeComponent(make_slides(3)),
        logger=FakeLogger(),
        source="x",
    )
    api = runtime.api
    api.predict([Slide(path="/lib/s00.png"), Slide(path="/lib/s01.png")])
    api.predict([Slide(path="/lib/s01.png"), Slide(path="/lib/s02.png")])
    assert [slide.path for slide in runtime.take_predictions()] == [
        "/lib/s00.png",
        "/lib/s01.png",
        "/lib/s02.png",
    ]
    assert runtime.take_predictions() == []
    assert isinstance(runtime._prediction_collector, _PredictionCollector)


def test_live_component_beat_advances_and_emits(qapp, tmp_path):
    source = (
        "class Controller:\n"
        "    def __init__(self, api):\n"
        "        self.api = api\n"
        "        self.events = []\n"
        "    def on_beat(self, api, beat):\n"
        "        api.next()\n"
        "        current = api.current()\n"
        "        api.predict([current])\n"
        "        api.show()\n"
        "    def on_slide_shown(self, api, record):\n"
        "        self.events.append((record.path, record.trigger))\n"
        "    def on_manual(self, api, record):\n"
        "        self.events.append((record.path, record.trigger))\n"
    )
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM,
            name="stream",
            hooks={},
            controller=write_controller(tmp_path, source),
        ),
    )
    slides_link = SlidesStreamChannel(parent=qapp, objectName="slides-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=slides_link)
    control_link = SlidesStreamControlChannel(parent=qapp, objectName="control-link")
    stream.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    slides_link.mark_linking_complete()
    control_link.mark_linking_complete()
    shown: list[str] = []
    predictions: list[list[str]] = []
    slides_link.signal_slide.connect(lambda env: shown.append(env.payload.path))
    slides_link.signal_prediction.connect(
        lambda env: predictions.append([s.path for s in env.payload.slides])
    )
    stream.set_slides(make_slides(4))

    assert stream.controller is not None
    stream.on_signal_beats_stream_beat(make_beat())
    assert shown == ["/lib/s01.png"]
    assert stream.history.history_length == 1
    assert predictions[-1] == ["/lib/s01.png"]
    recorded = stream.controller.controller.events
    assert recorded == [("/lib/s01.png", "beat")]

    # ручной NEXT: компонент сам двигает курсор, контроллер видит ручной показ
    stream.on_signal_slides_stream_control_action(next_action())
    assert shown[-1] == "/lib/s02.png"
    assert stream.history.history_length == 2
    assert recorded[-1] == ("/lib/s02.png", "manual")
    assert stream.controller.failures == 0


def test_live_component_exception_keeps_playback(qapp, tmp_path):
    source = (
        "class Controller:\n"
        "    def __init__(self, api):\n"
        "        self.api = api\n"
        "    def on_beat(self, api, beat):\n"
        "        raise RuntimeError('handler boom')\n"
        "    def on_manual(self, api, record):\n"
        "        self.api.log('manual seen: ' + record.path)\n"
    )
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM,
            name="stream",
            hooks={},
            controller=write_controller(tmp_path, source),
        ),
    )
    slides_link = SlidesStreamChannel(parent=qapp, objectName="slides-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=slides_link)
    control_link = SlidesStreamControlChannel(parent=qapp, objectName="control-link")
    stream.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    slides_link.mark_linking_complete()
    control_link.mark_linking_complete()
    shown: list[str] = []
    slides_link.signal_slide.connect(lambda env: shown.append(env.payload.path))
    stream.set_slides(make_slides(4))

    stream.on_signal_beats_stream_beat(make_beat())
    assert shown == []
    assert stream.controller.failures == 1

    # показ продолжается другим источником: ручной NEXT
    stream.on_signal_slides_stream_control_action(next_action())
    assert shown == ["/lib/s01.png"]
    assert stream.controller.failures == 1


def test_live_component_respects_consent(qapp, tmp_path):
    source = "class Controller:\n    pass\n"
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM,
            name="stream",
            hooks={},
            controller=write_controller(tmp_path, source),
            code=DENY_FILES,
        ),
    )
    slides_link = SlidesStreamChannel(parent=qapp, objectName="slides-link")
    stream.connect_channel(role=ConnectionRole.SOURCE, channel=slides_link)
    control_link = SlidesStreamControlChannel(parent=qapp, objectName="control-link")
    stream.connect_channel(role=ConnectionRole.TARGET, channel=control_link)
    slides_link.mark_linking_complete()
    control_link.mark_linking_complete()
    shown: list[str] = []
    slides_link.signal_slide.connect(lambda env: shown.append(env.payload.path))
    stream.set_slides(make_slides(4))

    assert stream.controller is None
    # без согласия работает прежний путь: на бите компонент двигает сам
    stream.on_signal_beats_stream_beat(make_beat())
    assert shown == ["/lib/s01.png"]
    stream.on_signal_slides_stream_control_action(next_action())
    assert shown == ["/lib/s01.png", "/lib/s02.png"]


def test_live_component_metadata_and_stop(qapp, tmp_path):
    source = (
        "class Controller:\n"
        "    def __init__(self, api):\n"
        "        self.api = api\n"
        "        self.metadata = 0\n"
        "        self.stopped = 0\n"
        "    def on_metadata_loaded(self, api):\n"
        "        self.metadata = len(api.metadata())\n"
        "    def on_stop(self, api):\n"
        "        self.stopped += 1\n"
    )
    stream = BaseSlidesStreamComponent(
        parent=qapp,
        component_config=BaseSlidesStreamComponentConfig(
            type=ComponentType.SLIDES_STREAM,
            name="stream",
            hooks={},
            controller=write_controller(tmp_path, source),
        ),
    )
    stream.set_slides(make_slides(2))
    stream.on_signal_metadata_metadata(
        GetMetadataResponse(data=[Metadata(id="/lib/s00.png", tags=["promo"], rate=3)])
    )
    controller = stream.controller.controller
    assert controller.metadata == 1
    stream.stop()
    stream.stop()
    assert controller.stopped == 1


def test_example_bundle_carries_controller():
    bundle = load_bundle(CONTROLLER_EXAMPLE)
    names = [path.name for path in bundle.code_files]
    assert names == ["controller.py"]
    stream = next(
        component for component in bundle.raw["components"] if component["type"] == "slides_stream"
    )
    assert stream["controller"] == str(CONTROLLER_EXAMPLE / "controller.py")
    # строгая схема принимает раскрытый путь и конфликтов не находит
    cfg = ComponentConfigSchema().load(stream)
    assert cfg.controller == str(CONTROLLER_EXAMPLE / "controller.py")
