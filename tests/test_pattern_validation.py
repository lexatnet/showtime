"""Регрессии валидации паттернов битстрима.

Пустой structure раньше доходил до рантайма и ронял приложение из слота
таймера (RuntimeError "Beat not found"); теперь отклоняется на уровне
Pattern и схемы конфига. 0 — «тихий» бит, валидное значение.
"""

import pytest
from marshmallow import ValidationError

from app.lib.component.beats_stream.timeline.pattern import Pattern
from app.lib.config.component.beats_stream.timeline.schema import (
    TimelineComponentConfigSchema,
)


def test_empty_structure_rejected():
    """Пустой паттерн не создаётся (раньше ронял таймер в рантайме)."""
    with pytest.raises(ValueError, match="structure must not be empty"):
        Pattern(id="x", name="x", structure=[])


def test_negative_structure_value_rejected():
    """Отрицательный accent не проходит."""
    with pytest.raises(ValueError, match="must not be negative"):
        Pattern(id="x", name="x", structure=[1, -5])


def test_zero_is_valid_quiet_beat():
    """0 — «тихий» бит, легитимное значение структуры."""
    p = Pattern(id="x", name="x", structure=[1, 0, 1, 0])
    assert p.length == 4
    assert p.depth == 2


def test_length_depth_mismatch_still_validated():
    """Валидация depth <= length при внешнем изменении сохранена."""
    p = Pattern(id="x", name="x", structure=[1, 0, 1, 0])
    with pytest.raises(ValueError, match="depth should be less or equal length"):
        p.length = 1


def test_schema_rejects_empty_pattern_structure():
    """Схема конфига отклоняет пустой structure до запуска приложения."""
    with pytest.raises(ValidationError, match="must not be empty"):
        TimelineComponentConfigSchema().load(
            {
                "type": "beats_stream_timeline",
                "name": "beats",
                "bpm": 120.0,
                "patterns": {"p1": []},
                "flow": ["p1"],
                "hooks": {},
            }
        )


def test_schema_rejects_negative_pattern_structure():
    """Схема конфига отклоняет отрицательный бит."""
    with pytest.raises(ValidationError, match="must not be negative"):
        TimelineComponentConfigSchema().load(
            {
                "type": "beats_stream_timeline",
                "name": "beats",
                "bpm": 120.0,
                "patterns": {"p1": [1, -1]},
                "flow": ["p1"],
                "hooks": {},
            }
        )


def test_schema_accepts_quiet_beats():
    """Схема принимает паттерн с «тихими» битами."""
    cfg = TimelineComponentConfigSchema().load(
        {
            "type": "beats_stream_timeline",
            "name": "beats",
            "bpm": 120.0,
            "patterns": {"p1": [1, 0, 1, 0]},
            "flow": ["p1"],
            "hooks": {},
        }
    )
    assert cfg.patterns["p1"].structure == [1, 0, 1, 0]
