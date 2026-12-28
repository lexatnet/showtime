"""Тесты BaseSlidesStreamAPI: разбор хуков и контекст исполнения скриптов."""

import logging
from fractions import Fraction

import pytest

from app.lib.component.base import BaseComponentLoggerAdapter
from app.lib.component.slides_stream.base.api import BaseSlidesStreamAPI
from app.lib.component.slides_stream.base.history import ShowHistory, ShowRecord
from app.lib.component.slides_stream.base.metadata_cache import SlideMetadataCache
from app.lib.component.slides_stream.base.playlist import Playlist
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.expressions import Context, ContextValue


class FakeComponent:
    """Двойник компонента, удовлетворяющий BaseSlidesStreamComponentProto."""

    def __init__(self):
        self.playlist = Playlist()
        self.metadata_cache = SlideMetadataCache()
        self.history = ShowHistory()
        self.next_slide_calls = 0
        self.emit_calls = 0

    @property
    def slides(self) -> list[Slide]:
        return self.playlist.slides

    @slides.setter
    def slides(self, slides: list[Slide]):
        self.playlist.slides = slides

    def set_next_slide(self):
        self.next_slide_calls += 1
        self.playlist.next()

    def set_current_slide(self, index: int):
        self.next_slide_calls = index
        self.playlist.set_current(index)

    def emit_current_slide(self):
        self.emit_calls += 1


class FakeLogger(logging.LoggerAdapter):
    """Логгер-двойник: собирает сообщения вместо отправки в систему."""

    def __init__(self):
        super().__init__(logging.getLogger("test-api"), {})
        self.messages: list = []

    def info(self, msg, *args, **kwargs):
        self.messages.append(msg)


def make_api(params=None):
    component = FakeComponent()
    api = BaseSlidesStreamAPI(component=component, logger=FakeLogger(), params=params or {})
    return api, component


def _record(
    path: str = "slide",
    index: int = 0,
    t_ns: int = 1,
    trigger: str = "beat",
    pattern_name: str | None = "rock",
    pattern_accent: float | None = 0.5,
) -> ShowRecord:
    return ShowRecord(
        path=path,
        index=index,
        t_ns=t_ns,
        trigger=trigger,
        pattern_name=pattern_name,
        pattern_accent=pattern_accent,
    )


def make_beat(pattern_name: str = "rock") -> Beat:
    return Beat(
        pattern_id="p1",
        pattern_name=pattern_name,
        pattern_part=PatternPart(Fraction(1, 2)),
        pattern_accent=PatternAccent(Fraction(0)),
        source="test-timeline",
    )


def test_logger_adapter_does_not_format_braces_in_message():
    """Фигурные скобки сообщения (pformat словаря) не ломают логгер."""
    adapter = BaseComponentLoggerAdapter(
        logger=logging.getLogger("test-adapter"), extra={"component": "stream"}
    )

    msg, _kwargs = adapter.process("{'shown_total': 3}", {})

    assert msg == "(stream): {'shown_total': 3}"


def test_logger_adapter_accepts_non_string_payload():
    """Объект канала (monitor_logger логирует Beat) не роняет логирование."""
    adapter = BaseComponentLoggerAdapter(
        logger=logging.getLogger("test-adapter"), extra={"component": "monitor"}
    )

    msg, _kwargs = adapter.process(make_beat(), {})

    assert msg.startswith("(monitor): ")
    assert "rock" in msg


class TestHookParsing:
    """Разбор параметров хуков из конфигурации."""

    def test_no_hooks_configured(self):
        api, _ = make_api()

        assert api.on_recept_beat_script is None
        assert api.on_after_metadata_loaded_script is None

    def test_hooks_are_compiled_from_params(self):
        api, _ = make_api(
            {"on_recept_beat": "log('beat')", "on_after_metadata_loaded": "log('meta')"}
        )

        assert api.on_recept_beat_script is not None
        assert api.on_after_metadata_loaded_script is not None

    def test_invalid_script_raises_at_construction(self):
        with pytest.raises(Exception):
            make_api({"on_recept_beat": "import os"})

    def test_hook_without_script_is_noop(self):
        api, component = make_api()

        api.on_recept_beat(beat=make_beat())
        api.on_after_metadata_loaded()

        assert component.next_slide_calls == 0
        assert component.emit_calls == 0


class TestScriptContext:
    """Контекст исполнения: хелперы работают с двойником компонента."""

    def test_get_slides_set_slides(self):
        api, component = make_api()
        s1, s2 = Slide(path="a.png"), Slide(path="b.png")
        ctx = api._get_script_context(hook_context=Context())

        ctx["set_slides"]([s1, s2])

        assert component.slides == [s1, s2]
        assert ctx["get_slides"]() == [s1, s2]

    def test_get_slide_metadata_rate_tags(self):
        api, component = make_api()
        slide = Slide(path="slide.png")
        meta = Metadata(id="slide.png", tags=["tag1"], rate=5)
        component.metadata_cache.set(metas=[meta])
        ctx = api._get_script_context(hook_context=Context())

        assert ctx["get_slide_metadata"](slide) == meta
        assert ctx["get_slide_rate"](slide) == 5
        assert ctx["get_slide_tags"](slide) == ["tag1"]

    def test_metadata_missing_returns_none(self):
        api, _ = make_api()
        ctx = api._get_script_context(hook_context=Context())
        slide = Slide(path="unknown.png")

        assert ctx["get_slide_metadata"](slide) is None
        assert ctx["get_slide_rate"](slide) is None
        assert ctx["get_slide_tags"](slide) is None

    def test_set_next_slide_and_emit(self):
        api, component = make_api()
        ctx = api._get_script_context(hook_context=Context())

        ctx["set_next_slide"]()
        ctx["emit_current_slide"]()

        assert component.next_slide_calls == 1
        assert component.emit_calls == 1

    def test_shuffling_keeps_elements(self):
        api, _ = make_api()
        ctx = api._get_script_context(hook_context=Context())
        sequence = [1, 2, 3, 4, 5]

        shuffled = ctx["shuffling"](sequence)

        assert sorted(shuffled) == sequence

    def test_load_from_context_reads_hook_context(self):
        api, _ = make_api()
        context = Context()
        context.add("key", "value")
        ctx = api._get_script_context(hook_context=context)

        assert ctx["load_from_context"]("key") == "value"

    def test_static_context_reused_between_calls(self):
        """Статические хелперы не пересоздаются на каждый бит."""
        api, _ = make_api()
        ctx1 = api._get_script_context(hook_context=Context())
        ctx2 = api._get_script_context(hook_context=Context())

        # load_from_context — per-call, остальные — общие объекты
        assert ctx1["load_from_context"] is not ctx2["load_from_context"]
        for name in (
            "get_slides",
            "set_slides",
            "get_slide_metadata",
            "get_slide_rate",
            "get_slide_tags",
            "fact",
            "recent_shows",
            "current_index",
            "set_current_slide",
            "shuffling",
            "set_next_slide",
            "emit_current_slide",
            "log",
        ):
            assert ctx1[name] is ctx2[name], name

        # per-call ключ не засоряет статический словарь
        assert "load_from_context" not in api._static_context

    def test_fact_returns_known_values_and_none_for_unknown(self):
        api, component = make_api()
        component.slides = [Slide(path="a"), Slide(path="b"), Slide(path="c")]
        component.playlist.set_current(1)
        component.history.record(_record(path="a", trigger="init"))
        component.history.commit("a")
        ctx = api._get_script_context(hook_context=Context())

        assert ctx["fact"]("shown_total") == 1
        assert ctx["fact"]("history_length") == 1
        assert ctx["fact"]("library_index") == 1
        assert ctx["fact"]("library_count") == 3
        assert ctx["fact"]("unknown") is None
        assert ctx["fact"](123) is None

    def test_recent_shows_returns_copies_in_chronological_order(self):
        api, component = make_api()
        records = [
            _record(path="a", t_ns=10),
            _record(path="b", t_ns=20),
            _record(path="c", t_ns=30),
        ]
        for record in records:
            component.history.record(record)
        ctx = api._get_script_context(hook_context=Context())

        recent = ctx["recent_shows"](2)
        assert [row["path"] for row in recent] == ["b", "c"]
        assert set(recent[0]) == {
            "path",
            "index",
            "t_ns",
            "trigger",
            "pattern_name",
            "pattern_accent",
        }

        recent[0]["path"] = "mutated"
        assert ctx["recent_shows"](2)[0]["path"] == "b"
        assert ctx["recent_shows"](0) == []
        assert ctx["recent_shows"](-1) == []
        assert ctx["recent_shows"]("bad") == []

    def test_current_index_and_set_current_slide(self):
        api, component = make_api()
        component.slides = [Slide(path="a"), Slide(path="b"), Slide(path="c")]
        ctx = api._get_script_context(hook_context=Context())

        assert ctx["current_index"]() == 0
        ctx["set_current_slide"](2)
        assert ctx["current_index"]() == 2
        assert component.playlist.current.path == "c"

        ctx["set_current_slide"](99)
        assert ctx["current_index"]() == 2
        ctx["set_current_slide"]("bad")
        assert ctx["current_index"]() == 2

    def test_fact_and_recent_available_to_script(self):
        api, component = make_api(
            {
                "on_after_metadata_loaded": (
                    "log(fact('shown_total'))\n"
                    "var_rows = recent_shows(5)\n"
                    "if var_rows:\n"
                    "    log(var_rows[0]['trigger'])\n"
                )
            }
        )
        component.history.record(_record(path="a", trigger="manual"))

        api.on_after_metadata_loaded()

        messages = [str(message) for message in api.logger.messages]
        assert any(message == "1" for message in messages)
        assert any("manual" in message for message in messages)

    def test_log_goes_to_logger(self):
        api, _ = make_api({"on_after_metadata_loaded": "log({'a': 1})"})

        api.on_after_metadata_loaded()

        assert api.logger.messages, "log() должен попасть в логгер"


class TestHookExecution:
    """Сквозное исполнение хуков на конфигурационных скриптах."""

    def test_on_recept_beat_executes_with_beat_context(self):
        api, component = make_api(
            {
                "on_recept_beat": (
                    "var_name = load_from_context('beat.pattern_name')\n"
                    "if var_name == 'rock':\n"
                    "    set_next_slide()\n"
                    "log(var_name)"
                )
            }
        )

        api.on_recept_beat(beat=make_beat(pattern_name="rock"))

        assert component.next_slide_calls == 1
        assert any("rock" in msg for msg in api.logger.messages)

    def test_on_recept_beat_context_has_origin_and_source(self):
        """Хук видит вид бита и имя компонента-источника."""
        api, component = make_api(
            {
                "on_recept_beat": (
                    "log(load_from_context('beat.origin'))\n"
                    "log(load_from_context('beat.source'))\n"
                    "if load_from_context('beat.source') == 'test-timeline':\n"
                    "    set_next_slide()"
                )
            }
        )

        api.on_recept_beat(beat=make_beat(pattern_name="rock"))

        assert component.next_slide_calls == 1
        assert any("timeline" in msg for msg in api.logger.messages)
        assert any("test-timeline" in msg for msg in api.logger.messages)

    def test_on_after_metadata_loaded_executes(self):
        api, component = make_api({"on_after_metadata_loaded": "emit_current_slide()"})

        api.on_after_metadata_loaded()

        assert component.emit_calls == 1

    def test_set_slides_via_hook_script(self):
        api, component = make_api({"on_after_metadata_loaded": "set_slides(get_slides())"})

        component.slides = [Slide(path="s.png")]
        api.on_after_metadata_loaded()

        assert [s.path for s in component.slides] == ["s.png"]

    def test_sandbox_bans_attribute_access(self):
        """ast_guard: доступ к атрибутам в скрипте отклоняется (песочница)."""
        with pytest.raises(Exception):
            make_api({"on_recept_beat": "().__class__"})
