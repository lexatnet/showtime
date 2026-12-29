"""Регрессия: все 6 действий таймлайна доходят и применяются.

NEXT_BEAT/PREV_BEAT/NEXT_PATTERN/PREV_PATTERN раньше бросали
NotImplementedError прямо из Qt-слота — UI эмитил их по шорткатам,
приложение падало без диагностики.
"""

import pytest

from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlAction,
    BeatsStreamTimelineControlChannel,
)
from app.lib.channel.connection_role import ConnectionRole
from app.lib.component.beats_stream.timeline.component import (
    TimelineBeatsStreamComponent,
)
from app.lib.component.ui.main.component import MainUIComponent
from app.lib.dto.component.beats_stream.timeline.config import (
    PatternConfig,
    TimelineBeatsStreamComponentConfig,
)
from app.lib.dto.component.ui.main.config import MainUIComponentConfig


@pytest.fixture
def wired(qapp):
    """Окно + UI + таймлайн, соединённые линком (см. test_ui_timeline_actions)."""
    ui = MainUIComponent(
        parent=qapp,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    beats = TimelineBeatsStreamComponent(
        parent=qapp,
        component_config=TimelineBeatsStreamComponentConfig(
            name="bs",
            type="beats_stream_timeline",  # type: ignore[arg-type]
            bpm=120.0,
            patterns={
                "p1": PatternConfig(name="p1", structure=[1, 0]),
                "p2": PatternConfig(name="p2", structure=[1, 0, 1]),
            },
            flow=["p1", "p2"],
            hooks={},
        ),
    )
    link = BeatsStreamTimelineControlChannel(parent=ui, objectName="link")
    ui.connect_channel(role=ConnectionRole.SOURCE, channel=link)
    beats.connect_channel(role=ConnectionRole.TARGET, channel=link)
    # контракт готовности: линковка завершена — каналом можно пользоваться
    link.mark_linking_complete()
    return ui.ui_main_window, beats


def test_next_pattern_advances_pattern(wired, qapp):
    """NEXT_PATTERN переключает паттерн (раньше NotImplementedError)."""
    window, beats = wired
    assert beats.timeline.current_pattern_index == 0

    window.next_pattern()
    qapp.processEvents()

    assert beats.timeline.current_pattern_index == 1
    assert beats.timeline.current_pattern_beat_index == 0


def test_prev_pattern_wraps_to_last(wired, qapp):
    """PREV_PATTERN с нулевого индекса оборачивается на последний."""
    window, beats = wired
    window.prev_pattern()
    qapp.processEvents()

    assert beats.timeline.current_pattern_index == 1
    assert beats.timeline.current_pattern_beat_index == 0


def test_next_beat_and_prev_beat_no_crash(wired, qapp):
    """NEXT_BEAT/PREV_BEAT применяются без исключения (сброс прогресса бита)."""
    window, beats = wired
    beats.timeline.tick()
    beats.timeline.tick()
    assert beats.timeline.current_pattern_beat_index > 0

    window.next_beat()
    qapp.processEvents()
    window.prev_beat()
    qapp.processEvents()

    assert beats.timeline._ticks_count == 0


def test_reset_pattern_progress_after_pattern_change(wired, qapp):
    """Полный цикл: next_pattern → тики → reset_pattern_progress."""
    window, beats = wired
    window.next_pattern()
    qapp.processEvents()
    beats.timeline.tick()
    beats.timeline.tick()
    assert beats.timeline.current_pattern_beat_index != 0

    window.reset_pattern_progress()
    qapp.processEvents()

    assert beats.timeline.current_pattern_index == 1
    assert beats.timeline.current_pattern_beat_index == 0
    assert beats.timeline._ticks_count == 0
