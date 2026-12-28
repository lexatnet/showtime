"""Декларативная политика показа слайдов: селектор по секции ``queue``.

Чистый модуль без Qt: получает библиотеку, метаданные и DTO ``QueueConfig``,
возвращает выбор/кандидатов и ведёт собственное состояние (курсоры топиков,
``show_counter``, защёлкнутые window-правила). Компонент ``slides_stream``
только связывает его с каналами (этап интеграции).

Модель (контракт ``queue`` — D1–D24 плана):

- библиотека — уникальные слайды по пути в порядке ``library.order``
  (``path`` — сортировка по пути, ``source`` — порядок источника) с
  необязательной перестановкой глобальным ``seed``;
- топик — материализованный список библиотеки по критериям (теги, рейтинг)
  с ``repeat`` (целое или ``"rate"``) и своим порядком/seed; дубликаты
  допустимы;
- выбор показа: ``pattern`` задаёт строгую ротацию — на позиции
  ``show_counter % len(pattern)`` берётся первый пригодный топик этой
  ротации; непригодные (пустой список или вес 0) пропускаются. Без
  ``pattern`` топик выбирается по весам детерминированно;
- внутри топика выбор последовательный по курсору, исчерпание — новый круг;
- правила (``scope: beat``/``window``) — левый fold действий над весом
  топика в порядке списка, clamp 0..1000 после каждого шага; если после
  правил все пригодные веса 0 — fallback «следующий слайд библиотеки» с
  warning, а не откат к базовым весам;
- псевдослучайность считается из ``(seed, show_counter, соль)`` хешем, а не
  мутирующим RNG: выбор и предсказание совпадают без общего состояния;
- ``show_counter`` и курсоры топиков растут только на коммит нового выбора;
  перемотка по истории (``rewind``) их не откатывает.
"""

import hashlib
import logging
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.slides_source.slide import Slide
from app.lib.dto.component.slides_stream.base.queue import (
    DEFAULT_DECAY_FACTOR,
    DEFAULT_DECAY_FLOOR,
    REPEAT_BY_RATE,
    RESET_AFTER_N,
    RESET_DECAY,
    RESET_NEVER,
    RESET_ON_HIT,
    WEIGHT_ADD,
    WEIGHT_MULTIPLY,
    QueueConfig,
    RuleConfig,
    TopicConfig,
)

#: сколько кандидатов предсказания отдавать по умолчанию (Q1 плана)
PREDICTION_TOP_K = 3
#: границы веса топика после каждого шага fold
WEIGHT_MIN = 0.0
WEIGHT_MAX = 1000.0


def _unit(*parts: Any) -> float:
    """Детерминированная дробь [0, 1) из частей ключа (без состояния RNG)."""
    key = ":".join(str(part) for part in parts).encode("utf-8")
    digest = hashlib.sha256(key).digest()
    return int.from_bytes(digest[:8], "big") / 2.0**64


def _derive_seed(seed: int, name: str) -> int:
    """Производный seed топика: глобальный seed + имя топика."""
    digest = hashlib.sha256(f"{seed}:{name}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


@dataclass(frozen=True)
class Selection:
    """Выбранный слайд: топик, позиция в его списке, признак fallback'а.

    ``topic`` — имя топика, из которого взят слайд; ``None`` у fallback'а
    «следующий слайд библиотеки». ``play_index`` — индекс в списке топика
    (для библиотеки — индекс в библиотеке), по нему коммит двигает курсор.
    """

    slide: Slide
    topic: str | None = None
    play_index: int = -1
    fallback: bool = False


@dataclass
class _TopicState:
    """Материализованный топик и его курсор (индекс следующего показа)."""

    name: str
    config: TopicConfig
    slides: list[Slide]
    cursor: int = 0
    paths: frozenset[str] = frozenset()


@dataclass
class _RuleState:
    """Жизненный цикл window-правила: латч, срок, остаток коррекции."""

    latched: bool = False
    prev_condition: bool = False
    selections: int = 0
    factor: float = 1.0


def _tags(meta: Metadata | None) -> set[str]:
    """Теги слайда; без метаданных — пусто."""
    if meta is None or not meta.tags:
        return set()
    return set(meta.tags)


def _rate(meta: Metadata | None) -> int:
    """Рейтинг слайда; без метаданных и ``None`` — 0."""
    if meta is None or meta.rate is None:
        return 0
    return int(meta.rate)


def matches_topic(
    path: str, topic: TopicConfig, metadata: Mapping[str, Metadata]
) -> bool:
    """Удовлетворяет ли слайд фильтрам топика (все условия объединяются по «И»)."""
    meta = metadata.get(path)
    tags = _tags(meta)
    rate = _rate(meta)
    if topic.tags_any and not (set(topic.tags_any) & tags):
        return False
    if topic.tags_all and not set(topic.tags_all) <= tags:
        return False
    if topic.tags_none and set(topic.tags_none) & tags:
        return False
    if topic.rate_min is not None and rate < topic.rate_min:
        return False
    if topic.rate_max is not None and rate > topic.rate_max:
        return False
    if topic.rated is True and rate <= 0:
        return False
    if topic.rated is False and rate > 0:
        return False
    return True


def build_library(slides: Iterable[Slide], config: QueueConfig) -> list[Slide]:
    """Библиотека: уникальные слайды по пути в порядке ``library``."""
    seen: set[str] = set()
    unique: list[Slide] = []
    for slide in slides:
        if slide.path in seen:
            continue
        seen.add(slide.path)
        unique.append(slide)
    if config.library.order == "path":
        unique.sort(key=lambda slide: slide.path)
    if config.library.shuffle:
        unique.sort(key=lambda slide: _unit(config.seed, "library", slide.path))
    return unique


def build_topic(
    name: str,
    topic: TopicConfig,
    library: list[Slide],
    metadata: Mapping[str, Metadata],
    *,
    seed: int,
) -> list[Slide]:
    """Материализовать топик: фильтры библиотеки, ``repeat``, свой порядок."""
    filtered = [
        slide for slide in library if matches_topic(slide.path, topic, metadata)
    ]
    expanded: list[Slide] = []
    for slide in filtered:
        if topic.repeat == REPEAT_BY_RATE:
            times = _rate(metadata.get(slide.path)) or 1
        else:
            times = int(topic.repeat)
        expanded.extend([slide] * times)
    if topic.shuffle:
        topic_seed = topic.seed if topic.seed is not None else _derive_seed(seed, name)
        # ключ — (слайд, номер вхождения): дубликаты перемешиваются между собой
        indexed = list(enumerate(expanded))
        indexed.sort(
            key=lambda pair: _unit(topic_seed, "topic", name, pair[1].path, pair[0])
        )
        expanded = [slide for _, slide in indexed]
    return expanded


class QueuePolicy:
    """Декларативный селектор показа: выбор, коммит, перемотка, кандидаты."""

    def __init__(
        self,
        config: QueueConfig,
        *,
        library: Iterable[Slide] = (),
        metadata: Mapping[str, Metadata] | None = None,
        logger: logging.Logger | logging.LoggerAdapter | None = None,
    ) -> None:
        """Собрать библиотеку и топики по ``config`` и метаданным.

        Args:
            config: DTO секции ``queue``.
            library: слайды источника (порядок как пришёл; дубли схлопнутся).
            metadata: путь слайда → метаданные; пусто — топики строятся по
                пустому кэшу (D24) и перестраиваются позже через :meth:`rebuild`.
            logger: логгер компонента; по умолчанию модульный.
        """
        self._config = config
        self._logger = logger or logging.getLogger(__name__)
        self._metadata: dict[str, Metadata] = dict(metadata or {})
        self._library: list[Slide] = []
        self._topics: dict[str, _TopicState] = {}
        self._rule_states: dict[int, _RuleState] = {
            index: _RuleState()
            for index, rule in enumerate(config.rules)
            if rule.scope == "window"
        }
        self._show_counter = 0
        self._current_path: str | None = None
        self._history: list[Selection] = []
        self._history_pos = -1
        self._revision = 0
        self.rebuild(library)

    # --- состояние и доступ к материализованным структурам -----------------

    @property
    def config(self) -> QueueConfig:
        """Конфиг политики."""
        return self._config

    @property
    def library(self) -> list[Slide]:
        """Библиотека: уникальные слайды по пути (копия списка)."""
        return list(self._library)

    @property
    def topics(self) -> dict[str, list[Slide]]:
        """Материализованные топики: имя → список слайдов (копии списков)."""
        return {name: list(state.slides) for name, state in self._topics.items()}

    def topic_length(self, name: str) -> int:
        """Длина списка топика (0 для неизвестного имени)."""
        state = self._topics.get(name)
        return len(state.slides) if state is not None else 0

    def topic_position(self, name: str) -> int:
        """Индекс в списке топика, с которого начнётся следующий показ."""
        state = self._topics.get(name)
        return state.cursor if state is not None else 0

    @property
    def show_counter(self) -> int:
        """Число коммитов новых выборов (позиция ``pattern``)."""
        return self._show_counter

    @property
    def revision(self) -> int:
        """Ревизия состояния: растёт на коммит и перестройку топиков."""
        return self._revision

    @property
    def current_path(self) -> str | None:
        """Путь последнего показанного слайда (``None`` до первого коммита)."""
        return self._current_path

    @property
    def history(self) -> list[Selection]:
        """История коммитов выборов (старые → новые, копия)."""
        return list(self._history)

    def rebuild(
        self,
        library: Iterable[Slide] | None = None,
        *,
        metadata: Mapping[str, Metadata] | None = None,
    ) -> None:
        """Пересобрать библиотеку и топики, сохранив курсоры по пути (Q8).

        Курсор топика ставится на текущий слайд, если он есть в новом списке;
        иначе сбрасывается в 0. Текущий слайд — последний из истории, чтобы
        перестройка не «прыгала» на первый слайд.
        """
        if metadata is not None:
            self._metadata = dict(metadata)
        if library is not None:
            self._library = build_library(library, self._config)
        current = self._current_path
        if current is None and self._history:
            current = self._history[self._history_pos].slide.path
        self._topics = {}
        for name, topic in self._config.topics.items():
            slides = build_topic(
                name,
                topic,
                self._library,
                self._metadata,
                seed=self._config.seed,
            )
            cursor = 0
            if current is not None:
                for index, slide in enumerate(slides):
                    if slide.path == current:
                        cursor = index
                        break
            self._topics[name] = _TopicState(
                name=name,
                config=topic,
                slides=slides,
                cursor=cursor,
                paths=frozenset(slide.path for slide in slides),
            )
        self._revision += 1

    # --- веса топиков и правила --------------------------------------------

    def weights(self, beat: Any | None = None) -> dict[str, float]:
        """Эффективные веса топиков для показа при бите ``beat``.

        База — ``weights`` конфига (отсутствующий топик = 1.0), затем левый
        fold действий активных правил в порядке списка с clamp 0..1000 после
        каждого шага. Мнение о состоянии не меняет (чистый расчёт).
        """
        weights = {
            name: float(self._config.weights.get(name, 1.0)) for name in self._topics
        }
        for index, rule in enumerate(self._config.rules):
            if rule.scope == "beat":
                active = self._beat_condition(rule, beat)
                factor = 1.0
            else:
                state = self._rule_states[index]
                active = state.latched
                factor = state.factor if rule.reset == RESET_DECAY else 1.0
            if not active or rule.topic not in weights:
                continue
            previous = weights[rule.topic]
            weights[rule.topic] = self._apply_action(previous, rule, factor)
            if self._logger.isEnabledFor(logging.DEBUG):
                # цепочка весов: видно, какое правило и на сколько сдвинуло вес
                self._logger.debug(
                    "queue: show %d weight %s %s %g: %.3f -> %.3f",
                    self._show_counter,
                    rule.topic,
                    rule.action,
                    rule.value,
                    previous,
                    weights[rule.topic],
                )
        return weights

    @staticmethod
    def _apply_action(weight: float, rule: RuleConfig, factor: float) -> float:
        """Применить действие правила к весу с clamp 0..1000."""
        if rule.action == WEIGHT_MULTIPLY:
            value = 1.0 + (rule.value - 1.0) * factor
            weight = weight * value
        elif rule.action == WEIGHT_ADD:
            weight = weight + rule.value * factor
        else:  # weight_set; decay для set запрещён схемой
            weight = rule.value
        return min(max(weight, WEIGHT_MIN), WEIGHT_MAX)

    @staticmethod
    def _beat_condition(rule: RuleConfig, beat: Any | None) -> bool:
        """Выполняется ли ``when`` beat-правила для текущего бита."""
        when = rule.when
        if not when:
            return True
        if beat is None:
            return False
        if "origin" in when and str(beat.origin) not in when["origin"]:
            return False
        if "source" in when and beat.source not in when["source"]:
            return False
        accent = getattr(beat, "pattern_accent", None)
        part = getattr(beat, "pattern_part", None)
        for low, high, value in (
            ("accent_min", "accent_max", accent),
            ("part_min", "part_max", part),
        ):
            if low in when or high in when:
                if value is None:
                    return False
                value = float(value)
                if low in when and value < when[low]:
                    return False
                if high in when and value > when[high]:
                    return False
        return True

    def _window_condition(self, rule: RuleConfig) -> bool:
        """Выполняется ли ``when`` window-правила по последним коммитам."""
        when = rule.when
        if not when:
            return True
        key, topic_name = next(iter(when.items()))
        topic = self._topics.get(topic_name)
        paths = topic.paths if topic is not None else frozenset()
        window = rule.window or 1
        if len(self._history) < window:
            # неполное окно — решение не принимается (иначе правило взводится
            # на старте, когда показов ещё нет)
            return False
        recent = self._history[max(0, len(self._history) - window) :]
        hit = any(selection.slide.path in paths for selection in recent)
        if key == "topic_present":
            return hit
        return not hit

    def _update_rules(self, shown: Selection) -> None:
        """Обновить жизненный цикл window-правил на коммите показа."""
        for index, rule in enumerate(self._config.rules):
            if rule.scope != "window":
                continue
            state = self._rule_states[index]
            if state.latched and rule.reset == RESET_ON_HIT:
                topic = self._topics.get(rule.topic)
                if topic is not None and matches_topic(
                    shown.slide.path, topic.config, self._metadata
                ):
                    state.latched = False
            if state.latched:
                state.selections += 1
                if rule.reset == RESET_AFTER_N:
                    if state.selections >= (rule.after_n or 1):
                        state.latched = False
                elif rule.reset == RESET_DECAY:
                    state.factor *= rule.decay_factor or DEFAULT_DECAY_FACTOR
                    if self._decay_spent(rule, state.factor):
                        state.latched = False
            condition = self._window_condition(rule)
            if condition and not state.prev_condition and not state.latched:
                state.latched = True
                state.selections = 1
                state.factor = 1.0
                if rule.reset == RESET_AFTER_N and state.selections >= (
                    rule.after_n or 1
                ):
                    # срок «один выбор» уже исчерпан самим триггером
                    state.latched = False
                elif rule.reset == RESET_NEVER:
                    self._logger.warning(
                        "queue: window rule for topic %s is latched with "
                        "reset: never — it will not be released until restart",
                        rule.topic,
                    )
            state.prev_condition = condition

    @staticmethod
    def _decay_spent(rule: RuleConfig, factor: float) -> bool:
        """Исчерпана ли коррекция ``decay`` (остаток ниже порога)."""
        floor = rule.decay_floor or DEFAULT_DECAY_FLOOR
        if rule.action == WEIGHT_MULTIPLY:
            return 1.0 + (rule.value - 1.0) * factor < floor
        return rule.value * factor < floor - 1.0

    # --- выбор и коммит -----------------------------------------------------

    def selection(self, beat: Any | None = None) -> Selection | None:
        """Выбрать показ для текущего состояния, не меняя его.

        Порядок: эффективные веса → пригодные топики (непустые, вес > 0) →
        топик по ``pattern``/весам → слайд по курсору топика. Если пригодных
        нет — fallback «следующий слайд библиотеки» с warning.
        """
        if not self._library:
            return None
        weights = self.weights(beat)
        usable = [
            name
            for name, state in self._topics.items()
            if state.slides and weights.get(name, 0.0) > WEIGHT_MIN
        ]
        topic_name = self._choose_topic(usable, weights)
        if topic_name is None:
            self._logger.warning(
                "queue: no eligible topic for show %d (empty topics or zero "
                "weights) — falling back to the next library slide",
                self._show_counter,
            )
            return self._library_fallback()
        state = self._topics[topic_name]
        index = state.cursor % len(state.slides)
        return Selection(slide=state.slides[index], topic=topic_name, play_index=index)

    def _choose_topic(
        self, usable: list[str], weights: Mapping[str, float]
    ) -> str | None:
        """Выбрать топик: строгая ротация ``pattern`` либо взвешенный жребий."""
        pattern = self._config.pattern
        if pattern:
            position = self._show_counter % len(pattern)
            for step in range(len(pattern)):
                name = pattern[(position + step) % len(pattern)]
                if name not in self._topics:
                    continue
                if name in usable:
                    return name
                self._logger.debug(
                    "queue: topic %s at pattern position %d is unusable "
                    "(empty list or zero weight), skipped",
                    name,
                    (position + step) % len(pattern),
                )
            return None
        total = sum(weights[name] for name in usable)
        if total <= WEIGHT_MIN:
            return None
        roll = _unit(self._config.seed, self._show_counter, "topic") * total
        acc = 0.0
        for name in usable:  # порядок конфига — часть детерминизма
            acc += weights[name]
            if roll < acc:
                return name
        return usable[-1]

    def _library_fallback(self) -> Selection | None:
        """Следующий слайд библиотеки за текущим (по её порядку, с заворотом)."""
        if not self._library:
            return None
        index = 0
        if self._current_path is not None:
            for position, slide in enumerate(self._library):
                if slide.path == self._current_path:
                    index = (position + 1) % len(self._library)
                    break
        return Selection(slide=self._library[index], play_index=index, fallback=True)

    def commit(self, selection: Selection | None) -> Selection | None:
        """Зафиксировать новый выбор: история, ``show_counter``, курсор, правила.

        Коммит нового выбора — единственное место, где растут ``show_counter``
        и курсор топика; PREV/повторный показ сюда не попадают.
        """
        if selection is None:
            return None
        del self._history[self._history_pos + 1 :]
        self._history.append(selection)
        self._history_pos = len(self._history) - 1
        self._current_path = selection.slide.path
        self._show_counter += 1
        if selection.topic is not None and not selection.fallback:
            state = self._topics.get(selection.topic)
            if state is not None and state.slides:
                state.cursor = (selection.play_index + 1) % len(state.slides)
        self._update_rules(selection)
        self._revision += 1
        return selection

    def select_and_commit(self, beat: Any | None = None) -> Selection | None:
        """Выбрать и сразу закоммитить показ (путь для бита)."""
        return self.commit(self.selection(beat))

    def rewind(self) -> Selection | None:
        """Перемотать показ на предыдущий выбор истории (без нового выбора).

        Счётчики и курсоры топиков не меняются: PREV не должен двигать
        адаптацию. ``None`` — история уже в начале.
        """
        if self._history_pos <= 0:
            return None
        self._history_pos -= 1
        selection = self._history[self._history_pos]
        # показываемое сейчас — это возвращённый выбор: fallback «следующий
        # слайд библиотеки» и перестройка топиков должны видеть именно его
        self._current_path = selection.slide.path
        return selection

    def advance_in_history(self) -> Selection | None:
        """Вернуть следующий по истории показ без нового выбора.

        ``None`` — история уже в конце: вызывающий должен коммитить свежий
        выбор, а не повторять показанное.
        """
        if self._history_pos >= len(self._history) - 1:
            return None
        self._history_pos += 1
        selection = self._history[self._history_pos]
        self._current_path = selection.slide.path
        return selection

    def _proposals(self, beat: Any | None, *, k: int) -> list[Selection]:
        """Упорядоченные предложения показа: точный выбор, затем альтернативы."""
        proposals: list[Selection] = []
        primary = self.selection(beat)
        if primary is not None:
            proposals.append(primary)
        weights = self.weights(beat)
        ordered = sorted(
            (
                name
                for name, state in self._topics.items()
                if state.slides and weights.get(name, 0.0) > WEIGHT_MIN
            ),
            key=lambda name: (-weights[name], list(self._topics).index(name)),
        )
        # минимум два шага по топику: иначе у top_candidate не будет
        # альтернативы, которой можно заменить только что показанный слайд
        steps = max(k, 2)
        for name in ordered:
            state = self._topics[name]
            for step in range(min(len(state.slides), steps)):
                index = (state.cursor + step) % len(state.slides)
                proposals.append(
                    Selection(slide=state.slides[index], topic=name, play_index=index)
                )
        unique: list[Selection] = []
        seen: set[str] = set()
        for proposal in proposals:
            path = proposal.slide.path
            if path in seen:
                continue
            seen.add(path)
            unique.append(proposal)
        return unique

    @staticmethod
    def _drop_excluded_top(
        proposals: list[Selection], exclude: str | None
    ) -> list[Selection]:
        """Убрать только что показанный слайд с вершины, если есть альтернатива."""
        if exclude is not None and len(proposals) > 1:
            if proposals[0].slide.path == exclude:
                return proposals[1:]
        return proposals

    def candidates(
        self,
        beat: Any | None = None,
        *,
        k: int = PREDICTION_TOP_K,
        exclude: str | None = None,
    ) -> list[Slide]:
        """Кандидаты следующего показа: первый — точный, остальные — варианты.

        Верхний кандидат — ровно то, что покажет :meth:`selection`; дальше —
        следующие слайды топиков по убыванию эффективного веса. ``exclude`` —
        путь только что показанного слайда: при наличии альтернатив он не
        попадает наверх (D11). Состояние не меняется.
        """
        if k <= 0 or not self._library:
            return []
        proposals = self._drop_excluded_top(self._proposals(beat, k=k), exclude)
        return [proposal.slide for proposal in proposals[:k]]

    def top_candidate(
        self, beat: Any | None = None, *, exclude: str | None = None
    ) -> Selection | None:
        """Верхний кандидат показа (``Selection``) без изменения состояния.

        Ровно то, что показал бы :meth:`selection`, с тем же исключением
        только что показанного слайда, что и в :meth:`candidates`.
        """
        if not self._library:
            return None
        proposals = self._drop_excluded_top(self._proposals(beat, k=1), exclude)
        return proposals[0] if proposals else None


__all__ = [
    "PREDICTION_TOP_K",
    "WEIGHT_MAX",
    "WEIGHT_MIN",
    "QueuePolicy",
    "Selection",
    "build_library",
    "build_topic",
    "matches_topic",
]
