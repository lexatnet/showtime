"""Тесты декларативной политики ``queue``: схема и Qt-free селектор."""

import logging
from fractions import Fraction
from typing import Any

import pytest
from marshmallow import ValidationError

from app.lib.component.slides_stream.base.queue_policy import (
    PREDICTION_TOP_K,
    QueuePolicy,
    Selection,
    build_library,
    build_topic,
)
from app.lib.config.component.schema import ComponentConfigSchema
from app.lib.dto.component.beats_stream.beat import Beat, BeatOrigin
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.config import (
    BaseSlidesStreamComponentConfig,
)
from app.lib.dto.component.slides_stream.base.queue import (
    LibraryConfig,
    QueueConfig,
    RuleConfig,
    TopicConfig,
)

# --- харнесс ---------------------------------------------------------------


def make_slides(count: int = 8) -> list[Slide]:
    return [Slide(path=f"/lib/slide{i:02d}.png") for i in range(count)]


def make_metadata(slides: list[Slide], promo_every: int = 2, promo_rate: int = 3):
    """Метаданные: каждый ``promo_every``-й слайд — promo; прочие без тегов."""
    meta = {}
    for index, slide in enumerate(slides):
        promo = promo_every > 0 and index % promo_every == 0
        meta[slide.path] = Metadata(
            id=slide.path,
            tags=["promo"] if promo else [],
            rate=promo_rate if promo else 1,
        )
    return meta


def make_policy(
    topics: dict[str, TopicConfig],
    *,
    slides: list[Slide] | None = None,
    metadata=None,
    seed: int = 1,
    weights: dict[str, float] | None = None,
    pattern=None,
    rules=(),
    logger=None,
) -> QueuePolicy:
    config = QueueConfig(
        seed=seed,
        topics=topics,
        weights=dict(weights or {}),
        pattern=tuple(pattern) if pattern is not None else None,
        rules=tuple(rules),
    )
    slides = make_slides() if slides is None else slides
    if metadata is None:
        metadata = make_metadata(slides)
    return QueuePolicy(config, library=slides, metadata=metadata, logger=logger)


def make_beat(
    *,
    origin: BeatOrigin = BeatOrigin.TIMELINE,
    source: str = "main-beats-stream",
    accent: float = 0.5,
    part: float = 0.5,
) -> Beat:
    return Beat(
        pattern_id="p1",
        pattern_name="rock",
        pattern_part=PatternPart(value=Fraction(part)),
        pattern_accent=PatternAccent(value=Fraction(accent)),
        source=source,
        origin=origin,
    )


def show_sequence(policy: QueuePolicy, count: int) -> list[tuple]:
    """Прогнать ``count`` показов и вернуть (топик, путь) каждого."""
    result = []
    for _ in range(count):
        selection = policy.select_and_commit()
        assert selection is not None
        result.append((selection.topic, selection.slide.path))
    return result


# --- схема -----------------------------------------------------------------


def load_component(**queue_extra) -> BaseSlidesStreamComponentConfig:
    payload = {
        "type": "slides_stream",
        "name": "stream",
        "hooks": {},
        "queue": {"topics": {"all": {}}, **queue_extra},
    }
    cfg = ComponentConfigSchema().load(payload)
    assert isinstance(cfg, BaseSlidesStreamComponentConfig)
    return cfg


def queue_of(cfg: BaseSlidesStreamComponentConfig) -> QueueConfig:
    assert cfg.queue is not None
    return cfg.queue


def load_rule(rule: dict, topics: dict | None = None) -> dict[str, Any]:
    return {
        "topics": topics or {"all": {}, "promo": {"tags_any": ["promo"]}},
        "rules": [rule],
    }


class TestQueueSchema:
    """Строгая схема: опечатки и несовместимости не доходят до рантайма."""

    def test_minimal_queue_loads(self):
        queue = queue_of(load_component())
        assert queue.seed == 1
        assert queue.library.order == "path"
        assert list(queue.topics) == ["all"]
        assert queue.pattern is None
        assert queue.rules == ()

    def test_full_queue_loads(self):
        cfg = load_component(
            seed=7,
            library={"order": "source", "shuffle": True},
            topics={
                "all": {},
                "promo": {
                    "tags_any": ["promo"],
                    "tags_none": ["draft"],
                    "tags_all": ["promo"],
                    "rate_min": 2,
                    "rate_max": 5,
                    "rated": True,
                    "repeat": "rate",
                    "shuffle": True,
                    "seed": 42,
                },
            },
            weights={"promo": 0.25},
            pattern=["all", "all", "all", "promo"],
            rules=[
                {
                    "scope": "beat",
                    "when": {"origin": ["timeline"], "accent_min": 0.5},
                    "then": {"topic": "promo", "weight_multiply": 2.0},
                }
            ],
        )
        queue = queue_of(cfg)
        assert queue.seed == 7
        assert queue.library.order == "source"
        assert queue.library.shuffle is True
        promo = queue.topics["promo"]
        assert promo.tags_any == ("promo",)
        assert promo.tags_none == ("draft",)
        assert promo.rate_min == 2
        assert promo.repeat == "rate"
        assert promo.seed == 42
        assert queue.weights == {"promo": 0.25}
        assert queue.pattern == ("all", "all", "all", "promo")
        rule = queue.rules[0]
        assert (rule.scope, rule.topic, rule.action, rule.value) == (
            "beat",
            "promo",
            "weight_multiply",
            2.0,
        )

    def test_window_rule_keeps_lifetime(self):
        cfg = load_component(
            **load_rule(
                {
                    "scope": "window",
                    "window": 12,
                    "when": {"topic_absent": "promo"},
                    "then": {"topic": "promo", "weight_add": 1.0},
                    "reset": "after_n",
                    "after_n": 3,
                }
            )
        )
        rule = queue_of(cfg).rules[0]
        assert rule.reset == "after_n"
        assert rule.after_n == 3
        assert rule.window == 12

    def test_window_rule_defaults_to_on_hit(self):
        cfg = load_component(
            **load_rule(
                {
                    "scope": "window",
                    "window": 4,
                    "when": {"topic_absent": "promo"},
                    "then": {"topic": "promo", "weight_set": 2.0},
                }
            )
        )
        assert queue_of(cfg).rules[0].reset == "on_hit"

    def test_queue_roundtrip_through_dump(self):
        schema = ComponentConfigSchema()
        cfg = schema.load(
            {
                "type": "slides_stream",
                "name": "stream",
                "hooks": {},
                "queue": {
                    "seed": 3,
                    "library": {"order": "source"},
                    "topics": {"all": {}, "promo": {"tags_any": ["promo"]}},
                    "weights": {"promo": 0.5},
                    "pattern": ["all", "promo"],
                    "rules": [
                        {
                            "scope": "window",
                            "window": 2,
                            "when": {"topic_absent": "promo"},
                            "then": {"topic": "promo", "weight_multiply": 2.0},
                        }
                    ],
                },
            }
        )
        dumped = schema.dump_component(cfg)
        assert dumped["queue"]["rules"][0]["then"] == {
            "topic": "promo",
            "weight_multiply": 2.0,
        }
        assert schema.load(dumped) == cfg

    @pytest.mark.parametrize(
        "queue_extra,fragment",
        [
            # reset/after_n/decay — только у window (beats действуют на текущий показ)
            (
                load_rule(
                    {
                        "scope": "beat",
                        "when": {},
                        "then": {"topic": "promo", "weight_multiply": 2.0},
                        "reset": "on_hit",
                    }
                ),
                "reset",
            ),
            (
                load_rule(
                    {
                        "scope": "beat",
                        "when": {},
                        "then": {"topic": "promo", "weight_multiply": 2.0},
                        "window": 4,
                    }
                ),
                "window",
            ),
            # неизвестный топик в then
            (
                load_rule(
                    {
                        "scope": "beat",
                        "when": {},
                        "then": {"topic": "ghost", "weight_multiply": 2.0},
                    }
                ),
                "ghost",
            ),
            # пустой pattern и неизвестное имя в нём
            ({"pattern": []}, "pattern"),
            ({"pattern": ["ghost"]}, "pattern"),
            # неизвестный топик в весах
            ({"weights": {"ghost": 1.0}}, "weights"),
            # repeat <= 0 и мусор вместо "rate"
            (
                {"topics": {"all": {"repeat": 0}}},
                "repeat",
            ),
            (
                {"topics": {"all": {"repeat": "2"}}},
                "repeat",
            ),
            # отрицательный вес
            ({"weights": {"all": -1.0}}, "weights"),
            # scope обязателен и известен: второго scope в одном правиле
            # JSON не выражает, поэтому проверяем отсутствие и опечатку
            (
                load_rule({"when": {}, "then": {"topic": "promo", "weight_add": 1}}),
                "scope",
            ),
            (
                load_rule(
                    {
                        "scope": "beatish",
                        "when": {},
                        "then": {"topic": "promo", "weight_add": 1},
                    }
                ),
                "scope",
            ),
            # ровно одно действие в then
            (
                load_rule(
                    {
                        "scope": "beat",
                        "when": {},
                        "then": {"topic": "promo", "weight_add": 1, "weight_set": 2},
                    }
                ),
                "then",
            ),
            # accent/part без origin — разная семантика у таймлайна и аудио
            (
                load_rule(
                    {
                        "scope": "beat",
                        "when": {"accent_min": 0.5},
                        "then": {"topic": "promo", "weight_multiply": 2.0},
                    }
                ),
                "origin",
            ),
            # неизвестное условие / срок жизни
            (
                load_rule(
                    {
                        "scope": "beat",
                        "when": {"volume_min": 0.5},
                        "then": {"topic": "promo", "weight_multiply": 2.0},
                    }
                ),
                "volume_min",
            ),
            (
                load_rule(
                    {
                        "scope": "window",
                        "when": {"topic_absent": "promo"},
                        "then": {"topic": "promo", "weight_multiply": 2.0},
                    }
                ),
                "window",
            ),
            (
                load_rule(
                    {
                        "scope": "window",
                        "window": 3,
                        "when": {"topic_absent": "promo"},
                        "then": {"topic": "promo", "weight_multiply": 2.0},
                        "reset": "after_n",
                    }
                ),
                "after_n",
            ),
            (
                load_rule(
                    {
                        "scope": "window",
                        "window": 3,
                        "when": {"topic_absent": "promo"},
                        "then": {"topic": "promo", "weight_set": 2.0},
                        "reset": "decay",
                    }
                ),
                "decay",
            ),
            # пустой набор топиков
            ({"topics": {}}, "topics"),
        ],
    )
    def test_queue_rejected(self, queue_extra, fragment):
        with pytest.raises(ValidationError) as excinfo:
            load_component(**queue_extra)
        assert fragment in str(excinfo.value.messages)

    @pytest.mark.parametrize("hook", ["on_recept_beat", "on_prediction"])
    def test_queue_conflicts_with_selection_hooks(self, hook):
        payload = {
            "type": "slides_stream",
            "name": "stream",
            "hooks": {hook: "return"},
            "queue": {"topics": {"all": {}}},
        }
        with pytest.raises(ValidationError) as excinfo:
            ComponentConfigSchema().load(payload)
        assert hook in str(excinfo.value.messages)

    def test_queue_allows_metadata_hook(self):
        payload = {
            "type": "slides_stream",
            "name": "stream",
            "hooks": {"on_after_metadata_loaded": "log(1)"},
            "queue": {"topics": {"all": {}}},
        }
        cfg = ComponentConfigSchema().load(payload)
        assert isinstance(cfg, BaseSlidesStreamComponentConfig)
        assert cfg.queue is not None

    def test_queue_conflicts_with_controller(self):
        """``controller`` появится в схеме на этапе 5 плана; пока строгая схема
        отвергает его как неизвестное поле — с ``queue`` тем более."""
        payload = {
            "type": "slides_stream",
            "name": "stream",
            "hooks": {},
            "controller": "/tmp/ctrl.py",
            "queue": {"topics": {"all": {}}},
        }
        with pytest.raises(ValidationError) as excinfo:
            ComponentConfigSchema().load(payload)
        assert "controller" in str(excinfo.value.messages)


# --- библиотека и топики ---------------------------------------------------


class TestLibrary:
    """Библиотека: уникальность по пути, порядок, seeded shuffle."""

    def test_dedupes_by_path_keeping_first(self):
        config = QueueConfig(topics={"all": TopicConfig()})
        slides = [Slide("b"), Slide("a"), Slide("b"), Slide("c")]
        assert [s.path for s in build_library(slides, config)] == ["a", "b", "c"]

    def test_order_source_keeps_source_order(self):
        config = QueueConfig(
            library=__import__(
                "app.lib.dto.component.slides_stream.base.queue",
                fromlist=["LibraryConfig"],
            ).LibraryConfig(order="source"),
            topics={"all": TopicConfig()},
        )
        slides = [Slide("b"), Slide("a"), Slide("c")]
        assert [s.path for s in build_library(slides, config)] == ["b", "a", "c"]

    def test_shuffle_is_deterministic_per_seed(self):
        slides = make_slides(10)
        first = build_library(slides, QueueConfig(seed=5, library=OrderShuffle()))
        second = build_library(slides, QueueConfig(seed=5, library=OrderShuffle()))
        other = build_library(slides, QueueConfig(seed=6, library=OrderShuffle()))
        assert [s.path for s in first] == [s.path for s in second]
        assert [s.path for s in first] != [s.path for s in other]


class OrderShuffle:
    """``LibraryConfig`` с shuffle для тестов (порядок пути по умолчанию)."""

    order = "path"
    shuffle = True


class TestTopics:
    """Топики: фильтры по метаданным, repeat, собственный порядок."""

    def test_empty_topic_config_takes_whole_library(self):
        slides = make_slides(4)
        policy = make_policy({"all": TopicConfig()}, slides=slides)
        assert [s.path for s in policy.topics["all"]] == [s.path for s in slides]

    def test_tag_filters_combine_with_and(self):
        slides = make_slides(4)
        metadata = {
            slides[0].path: Metadata(id=slides[0].path, tags=["promo", "hd"], rate=3),
            slides[1].path: Metadata(id=slides[1].path, tags=["promo"], rate=1),
            slides[2].path: Metadata(id=slides[2].path, tags=["hd"], rate=2),
            slides[3].path: Metadata(id=slides[3].path, tags=[], rate=0),
        }
        policy = make_policy(
            {
                "both": TopicConfig(tags_any=("promo", "hd"), tags_all=("promo", "hd")),
                "none": TopicConfig(tags_none=("promo",)),
                "any": TopicConfig(tags_any=("promo",)),
            },
            slides=slides,
            metadata=metadata,
        )
        assert [s.path for s in policy.topics["both"]] == [slides[0].path]
        assert [s.path for s in policy.topics["none"]] == [
            slides[2].path,
            slides[3].path,
        ]
        assert [s.path for s in policy.topics["any"]] == [
            slides[0].path,
            slides[1].path,
        ]

    def test_rate_filters_and_rated(self):
        slides = make_slides(3)
        metadata = {
            slides[0].path: Metadata(id=slides[0].path, tags=[], rate=5),
            slides[1].path: Metadata(id=slides[1].path, tags=[], rate=2),
            # без метаданных: rate = 0, tags = []
            slides[2].path: Metadata(id=slides[2].path, tags=[], rate=0),
        }
        policy = make_policy(
            {
                "top": TopicConfig(rate_min=3),
                "low": TopicConfig(rate_max=2),
                "rated": TopicConfig(rated=True),
                "unrated": TopicConfig(rated=False),
            },
            slides=slides,
            metadata=metadata,
        )
        assert [s.path for s in policy.topics["top"]] == [slides[0].path]
        assert [s.path for s in policy.topics["low"]] == [
            slides[1].path,
            slides[2].path,
        ]
        assert [s.path for s in policy.topics["rated"]] == [
            slides[0].path,
            slides[1].path,
        ]
        assert [s.path for s in policy.topics["unrated"]] == [slides[2].path]

    def test_missing_metadata_is_empty_tags_and_zero_rate(self):
        """D24: без метаданных топик строится по пустому кэшу, а не умирает."""
        slides = make_slides(3)
        policy = make_policy(
            {"promo": TopicConfig(tags_any=("promo",)), "all": TopicConfig()},
            slides=slides,
            metadata={},
        )
        assert policy.topics["promo"] == []
        assert len(policy.topics["all"]) == 3

    def test_repeat_int_duplicates_consecutively(self):
        slides = make_slides(2)
        topic = TopicConfig(repeat=3)
        built = build_topic("all", topic, slides, {}, seed=1)
        assert [s.path for s in built] == [
            slides[0].path,
            slides[0].path,
            slides[0].path,
            slides[1].path,
            slides[1].path,
            slides[1].path,
        ]

    def test_repeat_rate_uses_slide_rate(self):
        slides = make_slides(3)
        metadata = {
            slides[0].path: Metadata(id=slides[0].path, tags=[], rate=3),
            slides[1].path: Metadata(id=slides[1].path, tags=[], rate=None),
            slides[2].path: Metadata(id=slides[2].path, tags=[], rate=0),
        }
        built = build_topic("promo", TopicConfig(repeat="rate"), slides, metadata, seed=1)
        assert [s.path for s in built] == [
            slides[0].path,
            slides[0].path,
            slides[0].path,
            slides[1].path,
            slides[2].path,
        ]

    def test_topic_shuffle_deterministic_and_seeded(self):
        slides = make_slides(10)
        first = build_topic("all", TopicConfig(shuffle=True), slides, {}, seed=11)
        second = build_topic("all", TopicConfig(shuffle=True), slides, {}, seed=11)
        other = build_topic("all", TopicConfig(shuffle=True, seed=99), slides, {}, seed=11)
        assert [s.path for s in first] == [s.path for s in second]
        assert [s.path for s in first] != [s.path for s in other]
        assert sorted(s.path for s in first) == sorted(s.path for s in slides)

    def test_topic_shuffle_keeps_duplicates(self):
        slides = make_slides(2)
        built = build_topic("all", TopicConfig(repeat=2, shuffle=True), slides, {}, seed=1)
        assert len(built) == 4


# --- выбор топика и слайда --------------------------------------------------


class TestSelection:
    """Pattern, веса, последовательность внутри топика."""

    def test_pattern_rotation_every_fourth_promo(self):
        policy = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            pattern=["all", "all", "all", "promo"],
        )
        topics = [topic for topic, _ in show_sequence(policy, 8)]
        assert topics == ["all", "all", "all", "promo"] * 2

    def test_topic_runs_sequentially_without_random_repeats(self):
        policy = make_policy({"all": TopicConfig()})
        shown = [path for _, path in show_sequence(policy, 8)]
        assert len(set(shown)) == 8  # круг без повторов
        assert shown[0] != shown[1]

    def test_empty_topic_in_pattern_is_skipped(self, caplog):
        policy = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("nope",))},
            pattern=["all", "promo"],
        )
        with caplog.at_level(
            logging.DEBUG, logger="app.lib.component.slides_stream.base.queue_policy"
        ):
            topics = [topic for topic, _ in show_sequence(policy, 4)]
        assert topics == ["all", "all", "all", "all"]

    def test_zero_weight_excludes_topic_even_in_pattern(self):
        policy = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            weights={"promo": 0.0},
            pattern=["all", "promo"],
        )
        assert [topic for topic, _ in show_sequence(policy, 6)] == ["all"] * 6

    def test_all_zero_weights_fall_back_to_next_library_slide(self, caplog):
        slides = make_slides(4)
        policy = make_policy(
            {"all": TopicConfig()},
            slides=slides,
            weights={"all": 0.0},
        )
        with caplog.at_level(
            logging.WARNING, logger="app.lib.component.slides_stream.base.queue_policy"
        ):
            shown = [path for _, path in show_sequence(policy, 3)]
        # «следующий слайд библиотеки» идёт по её порядку даже при весе 0
        assert shown == [slides[0].path, slides[1].path, slides[2].path]
        assert any("falling back" in record.message for record in caplog.records)

    def test_without_pattern_weights_choose_topic(self):
        """Один допустимый топик — вес не участвует; два — участвует."""
        slides = make_slides(6)
        metadata = make_metadata(slides)
        single = make_policy(
            {"all": TopicConfig()},
            slides=slides,
            metadata=metadata,
            weights={"all": 0.0},
        )
        # вес 0 исключает единственный топик → fallback, а не игнор веса
        assert single.selection().fallback is True

        weighted = make_policy(
            {
                "all": TopicConfig(tags_none=("promo",)),
                "promo": TopicConfig(tags_any=("promo",)),
            },
            slides=slides,
            metadata=metadata,
            weights={"all": 1.0, "promo": 1000.0},
        )
        topics = [topic for topic, _ in show_sequence(weighted, 12)]
        assert topics.count("promo") > topics.count("all")

    def test_policy_round_robin_restarts_after_exhaustion(self):
        slides = make_slides(3)
        policy = make_policy({"all": TopicConfig()}, slides=slides)
        shown = [path for _, path in show_sequence(policy, 4)]
        assert shown == [
            slides[0].path,
            slides[1].path,
            slides[2].path,
            slides[0].path,
        ]

    def test_selection_is_pure_until_commit(self):
        policy = make_policy({"all": TopicConfig()})
        first = policy.selection()
        second = policy.selection()
        assert first == second
        assert policy.show_counter == 0
        policy.commit(first)
        assert policy.show_counter == 1
        assert policy.selection() != first


# --- веса и fold ------------------------------------------------------------


class TestWeights:
    """Fold действий, clamp, порядок и семантика set/add/multiply."""

    def test_fold_example_from_contract(self):
        """0.25 → ×3 → 0.75 → +0.5 → 1.25 → set 0.1 → 0.1."""
        rules = (
            RuleConfig(scope="beat", topic="promo", action="weight_multiply", value=3.0),
            RuleConfig(scope="beat", topic="promo", action="weight_add", value=0.5),
            RuleConfig(scope="beat", topic="promo", action="weight_set", value=0.1),
        )
        policy = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            weights={"promo": 0.25},
            rules=rules,
        )
        assert policy.weights()["promo"] == pytest.approx(0.1)

        policy_partial = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            weights={"promo": 0.25},
            rules=rules[:2],
        )
        assert policy_partial.weights()["promo"] == pytest.approx(1.25)

    def test_fold_order_is_semantic(self):
        """Сложение и умножение не коммутируют: порядок списка виден в весе."""

        def build(rules):
            return make_policy(
                {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
                weights={"promo": 1.0},
                rules=rules,
            ).weights()["promo"]

        multiply_first = build(
            (
                RuleConfig(scope="beat", topic="promo", action="weight_multiply", value=2.0),
                RuleConfig(scope="beat", topic="promo", action="weight_add", value=1.0),
            )
        )
        add_first = build(
            (
                RuleConfig(scope="beat", topic="promo", action="weight_add", value=1.0),
                RuleConfig(scope="beat", topic="promo", action="weight_multiply", value=2.0),
            )
        )
        assert multiply_first == pytest.approx(3.0)
        assert add_first == pytest.approx(4.0)

    def test_weight_clamped_after_each_step(self):
        rules = (
            RuleConfig(scope="beat", topic="promo", action="weight_multiply", value=1000.0),
            RuleConfig(scope="beat", topic="promo", action="weight_add", value=1000.0),
        )
        policy = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            weights={"promo": 10.0},
            rules=rules,
        )
        assert policy.weights()["promo"] == 1000.0

    def test_absent_weight_defaults_to_one(self):
        policy = make_policy({"all": TopicConfig()})
        assert policy.weights()["all"] == 1.0


# --- beat-правила -----------------------------------------------------------


class TestBeatRules:
    """Beat-правила действуют на текущий показ и не имеют срока жизни."""

    def rule(self, **when) -> RuleConfig:
        return RuleConfig(
            scope="beat",
            topic="promo",
            action="weight_multiply",
            value=2.0,
            when=dict(when),
        )

    def build(self, rule: RuleConfig):
        return make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            rules=(rule,),
        )

    def test_origin_condition(self):
        policy = self.build(self.rule(origin=["timeline"]))
        assert policy.weights(make_beat(origin=BeatOrigin.TIMELINE))["promo"] == 2.0
        assert policy.weights(make_beat(origin=BeatOrigin.AUDIO))["promo"] == 1.0
        assert policy.weights(None)["promo"] == 1.0

    def test_source_condition(self):
        policy = self.build(self.rule(source=["other"]))
        assert policy.weights(make_beat(source="main-beats-stream"))["promo"] == 1.0
        assert policy.weights(make_beat(source="other"))["promo"] == 2.0

    def test_accent_and_part_thresholds(self):
        policy = self.build(self.rule(origin=["timeline"], accent_min=0.5))
        assert policy.weights(make_beat(accent=0.75))["promo"] == 2.0
        assert policy.weights(make_beat(accent=0.25))["promo"] == 1.0

        policy = self.build(self.rule(origin=["timeline"], part_max=0.5))
        assert policy.weights(make_beat(part=0.25))["promo"] == 2.0
        assert policy.weights(make_beat(part=0.75))["promo"] == 1.0

    def test_empty_when_always_applies(self):
        policy = self.build(self.rule())
        assert policy.weights(None)["promo"] == 2.0

    def test_beat_rule_does_not_latch(self):
        policy = self.build(self.rule(origin=["timeline"]))
        beat = make_beat(origin=BeatOrigin.TIMELINE)
        for _ in range(3):
            policy.select_and_commit(beat)
        assert policy.weights(None)["promo"] == 1.0


# --- window-правила ---------------------------------------------------------


class TestWindowRules:
    """Латч, срок жизни, hit по предикату слайда, повторный взвод."""

    def build(
        self,
        *,
        window=3,
        reset="on_hit",
        action="weight_multiply",
        after_n=None,
        value=4.0,
        topic_absent="promo",
    ):
        slides = make_slides(6)
        metadata = make_metadata(slides)
        rule = RuleConfig(
            scope="window",
            topic="promo",
            action=action,
            value=value,
            when={"topic_absent": topic_absent},
            window=window,
            reset=reset,
            after_n=after_n,
        )
        policy = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            slides=slides,
            metadata=metadata,
            rules=(rule,),
        )
        return policy, slides

    @staticmethod
    def commit_topic(policy: QueuePolicy, slides, topic: str, index: int = 0):
        slide = slides[index]
        policy.commit(Selection(slide=slide, topic=topic, play_index=index))

    def test_condition_waits_for_full_window(self):
        policy, slides = self.build(window=3)
        self.commit_topic(policy, slides, "all", 1)
        assert policy.weights()["promo"] == 1.0
        self.commit_topic(policy, slides, "all", 1)
        assert policy.weights()["promo"] == 1.0
        self.commit_topic(policy, slides, "all", 1)
        # три показа без promo — окно заполнено, правило взведено
        assert policy.weights()["promo"] == 4.0

    def test_on_hit_resets_on_matching_slide_not_topic_name(self):
        policy, slides = self.build(window=2)
        self.commit_topic(policy, slides, "all", 1)
        self.commit_topic(policy, slides, "all", 1)
        assert policy.weights()["promo"] == 4.0
        # promo-слайд, показанный «из другого топика», — всё равно hit
        promo_index = next(
            i
            for i, slide in enumerate(slides)
            if slide.path in {item.path for item in policy.topics["promo"]}
        )
        self.commit_topic(policy, slides, "all", promo_index)
        assert policy.weights()["promo"] == 1.0

    def test_after_n_limits_lifetime(self):
        """``after_n`` считает выбор-триггер включительно: живёт N-1 показов."""
        policy, slides = self.build(window=1, reset="after_n", after_n=3)
        self.commit_topic(policy, slides, "all", 1)  # 1-й — триггер
        assert policy.weights()["promo"] == 4.0
        self.commit_topic(policy, slides, "all", 1)  # 2-й
        assert policy.weights()["promo"] == 4.0
        self.commit_topic(policy, slides, "all", 1)  # 3-й — последний
        assert policy.weights()["promo"] == 1.0
        self.commit_topic(policy, slides, "all", 1)  # 4-й — срока нет
        assert policy.weights()["promo"] == 1.0

    def test_after_n_one_never_affects_a_show(self):
        """``after_n: 1`` = срок исчерпан триггером: коррекции не будет."""
        policy, slides = self.build(window=1, reset="after_n", after_n=1)
        self.commit_topic(policy, slides, "all", 1)
        assert policy.weights()["promo"] == 1.0

    def test_decay_reduces_correction_then_releases(self):
        policy, slides = self.build(window=1, reset="decay", value=2.0)
        self.commit_topic(policy, slides, "all", 1)
        weights = []
        for _ in range(10):
            weights.append(policy.weights()["promo"])
            self.commit_topic(policy, slides, "all", 1)
        # 2 → 1.5 → 1.25 → ... и отпускает, когда остаток < порога
        assert weights[0] == pytest.approx(2.0)
        assert weights[1] == pytest.approx(1.5)
        assert weights[2] == pytest.approx(1.25)
        assert weights[-1] == pytest.approx(1.0)

    def test_decay_factor_and_floor_from_rule(self):
        slides = make_slides(4)
        metadata = make_metadata(slides)
        rule = RuleConfig(
            scope="window",
            topic="promo",
            action="weight_multiply",
            value=3.0,
            when={"topic_absent": "promo"},
            window=1,
            reset="decay",
            decay_factor=0.1,
            decay_floor=1.5,
        )
        policy = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            slides=slides,
            metadata=metadata,
            rules=(rule,),
        )
        self.commit_topic(policy, slides, "all", 1)
        assert policy.weights()["promo"] == pytest.approx(3.0)
        self.commit_topic(policy, slides, "all", 1)  # factor 0.1 → 1.2 < 1.5
        assert policy.weights()["promo"] == pytest.approx(1.0)

    def test_never_stays_latched_and_warns(self, caplog):
        policy, slides = self.build(window=1, reset="never")
        with caplog.at_level(
            logging.WARNING, logger="app.lib.component.slides_stream.base.queue_policy"
        ):
            self.commit_topic(policy, slides, "all", 1)
            for _ in range(5):
                self.commit_topic(policy, slides, "all", 1)
        assert policy.weights()["promo"] == 4.0
        assert any("reset: never" in record.message for record in caplog.records)

    def test_rearm_requires_false_to_true_transition(self):
        slides = make_slides(6)
        metadata = make_metadata(slides)
        rule = RuleConfig(
            scope="window",
            topic="promo",
            action="weight_multiply",
            value=4.0,
            when={"topic_present": "promo"},
            window=2,
            reset="after_n",
            after_n=2,
        )
        policy = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            slides=slides,
            metadata=metadata,
            rules=(rule,),
        )
        promo_index = next(
            i
            for i, slide in enumerate(slides)
            if slide.path in {item.path for item in policy.topics["promo"]}
        )
        # окно из двух promo-показов взводит правило
        self.commit_topic(policy, slides, "all", promo_index)
        self.commit_topic(policy, slides, "all", 1)
        assert policy.weights()["promo"] == 4.0
        # после исчерпания срока условие всё ещё true — правило не взводится
        self.commit_topic(policy, slides, "all", promo_index)
        assert policy.weights()["promo"] == 1.0
        # условие остаётся true (окно из promo-показов) — повторный взвод
        # возможен только после false→true, то есть после ухода promo из окна
        self.commit_topic(policy, slides, "all", 1)
        self.commit_topic(policy, slides, "all", 1)
        self.commit_topic(policy, slides, "all", 1)
        assert policy.weights()["promo"] == 1.0
        self.commit_topic(policy, slides, "all", promo_index)
        assert policy.weights()["promo"] == 4.0


# --- детерминизм, история, кандидаты ---------------------------------------


class TestDeterminismAndNavigation:
    """Чистая псевдослучайность, перемотка, кандидаты предсказания."""

    def test_two_runs_with_same_seed_are_identical(self):
        def run(seed: int) -> list[tuple]:
            policy = make_policy(
                {
                    "all": TopicConfig(tags_none=("promo",)),
                    "promo": TopicConfig(tags_any=("promo",), shuffle=True),
                },
                seed=seed,
                weights={"all": 1.0, "promo": 1.0},
            )
            return show_sequence(policy, 15)

        assert run(3) == run(3)
        assert run(3) != run(4)

    def test_seed_affects_library_shuffle(self):
        slides = make_slides(8)

        class Config:
            order = "path"
            shuffle = True

        config_a = QueueConfig(seed=1, library=Config(), topics={"all": TopicConfig()})
        config_b = QueueConfig(seed=2, library=Config(), topics={"all": TopicConfig()})
        assert [s.path for s in build_library(slides, config_a)] != [
            s.path for s in build_library(slides, config_b)
        ]

    def test_rewind_does_not_move_counters(self):
        policy = make_policy({"all": TopicConfig()})
        first = policy.select_and_commit()
        policy.select_and_commit()
        counter = policy.show_counter
        cursor = policy.topic_position("all")

        rewound = policy.rewind()
        assert rewound == first
        assert policy.show_counter == counter
        assert policy.topic_position("all") == cursor
        # повторный показ после PREV — не новый выбор
        assert policy.rewind() is None

    def test_rewind_at_start_and_forward(self):
        policy = make_policy({"all": TopicConfig()})
        assert policy.rewind() is None
        selections = [policy.select_and_commit() for _ in range(3)]
        assert policy.advance_in_history() is None
        assert policy.rewind() == selections[1]
        assert policy.rewind() == selections[0]
        assert policy.advance_in_history() == selections[1]

    def test_commit_after_rewind_drops_future(self):
        policy = make_policy({"all": TopicConfig()})
        first = policy.select_and_commit()
        policy.select_and_commit()
        policy.rewind()
        policy.commit(first)
        assert [item.slide.path for item in policy.history] == [
            first.slide.path,
            first.slide.path,
        ]

    def test_candidates_top_matches_selection(self):
        policy = make_policy(
            {"all": TopicConfig(), "promo": TopicConfig(tags_any=("promo",))},
            pattern=["all", "all", "promo"],
        )
        selection = policy.selection()
        assert policy.candidates()[0] == selection.slide

    def test_candidates_do_not_mutate_state(self):
        policy = make_policy({"all": TopicConfig()})
        revision = policy.revision
        policy.candidates()
        assert policy.revision == revision
        assert policy.show_counter == 0
        assert policy.history == []

    def test_candidates_count_and_dedup(self):
        policy = make_policy({"all": TopicConfig()})
        candidates = policy.candidates(k=PREDICTION_TOP_K)
        assert len(candidates) == PREDICTION_TOP_K
        assert len({slide.path for slide in candidates}) == PREDICTION_TOP_K

    def test_candidates_exclude_current_slide_when_alternatives_exist(self):
        slides = make_slides(4)
        policy = make_policy({"all": TopicConfig()}, slides=slides)
        current = slides[0].path
        candidates = policy.candidates(exclude=current)
        assert candidates[0].path != current
        # без альтернатив (один слайд) показанный остаётся кандидатом
        single = make_policy({"all": TopicConfig()}, slides=slides[:1])
        assert single.candidates(exclude=slides[0].path) == slides[:1]

    def test_rebuild_keeps_topic_cursor_on_current_slide(self):
        slides = make_slides(5)
        policy = make_policy({"all": TopicConfig()}, slides=slides)
        for _ in range(2):
            policy.select_and_commit()
        current = policy.current_path
        policy.rebuild()
        position = policy.topic_position("all")
        assert policy.topics["all"][position].path == current

    def test_rebuild_drops_cursor_when_slide_removed(self):
        slides = make_slides(4)
        policy = make_policy({"all": TopicConfig()}, slides=slides)
        for _ in range(3):
            policy.select_and_commit()
        current = policy.current_path
        remaining = [slide for slide in slides if slide.path != current]
        policy.rebuild(remaining)
        assert policy.topic_position("all") == 0
