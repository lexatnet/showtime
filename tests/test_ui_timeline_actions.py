"""Регрессия: команды таймлайна из окна доходят до генератора битов.

Проверяет полный путь сигнал окна → MainUIComponent → канал-линк →
TimelineBeatsStreamComponent: сброс прогресса бита/паттерна должен
менять состояние таймлайна (регрессия двойной обёртки ActionData).
"""

import pytest

from app.lib.channel.beats_stream_timeline_control import (
    BeatsStreamTimelineControlAction,
    BeatsStreamTimelineControlActionData,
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
    """Окно + UI-компонент + генератор, соединённые линком.

    Фикстура держит ссылку на ``ui`` весь тест: без неё компонент
    собирается GC (parent=None), за ним удаляется локальный канал и
    рвётся соединение линка.
    """
    ui = MainUIComponent(
        parent=None,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    bs = TimelineBeatsStreamComponent(
        parent=None,
        component_config=TimelineBeatsStreamComponentConfig(
            name="bs",
            type="beats_stream_timeline",  # type: ignore[arg-type]
            bpm=120.0,
            patterns={"p1": PatternConfig(name="p1", structure=[1, 0, 1, 0])},
            flow=["p1"],
            hooks={},
        ),
    )

    # Линк должен жить весь тест: без родителя его C++-объект удаляет GC
    # и цепочка ui → link → bs рвётся.
    link = BeatsStreamTimelineControlChannel(parent=ui, objectName="link")
    ui.connect_channel(role=ConnectionRole.SOURCE, channel=link)
    bs.connect_channel(role=ConnectionRole.TARGET, channel=link)
    # контракт готовности: линковка завершена — каналом можно пользоваться
    link.mark_linking_complete()
    return ui, ui.ui_main_window, bs


@pytest.mark.parametrize(
    "window_method, expected_action",
    [
        ("reset_beat_progress", BeatsStreamTimelineControlAction.RESET_BEAT),
        ("reset_pattern_progress", BeatsStreamTimelineControlAction.RESET_PATTERN),
        ("next_beat", BeatsStreamTimelineControlAction.NEXT_BEAT),
        ("prev_beat", BeatsStreamTimelineControlAction.PREV_BEAT),
        ("next_pattern", BeatsStreamTimelineControlAction.NEXT_PATTERN),
        ("prev_pattern", BeatsStreamTimelineControlAction.PREV_PATTERN),
    ],
)
def test_window_timeline_actions_deliver_correct_action(
    wired, qapp, window_method, expected_action
):
    """Каждый метод окна доезжает до канала генератора с корректным action."""
    _, window, _ = wired
    received: list[BeatsStreamTimelineControlActionData] = []

    window.signal_timeline_action.connect(lambda action: received.append(action))
    getattr(window, window_method)()
    qapp.processEvents()

    assert len(received) == 1
    assert isinstance(received[0], BeatsStreamTimelineControlActionData)
    assert received[0].action is expected_action


def test_reset_pattern_progress_reaches_timeline(wired, qapp):
    """Сброс прогресса паттерна из окна сбрасывает состояние таймлайна."""
    _, window, beats = wired
    beats.timeline.tick()
    beats.timeline.tick()
    beats.timeline.tick()
    assert (
        beats.timeline.current_pattern_beat_index != 0
        or beats.timeline._ticks_count != 0
    )

    window.reset_pattern_progress()
    qapp.processEvents()

    assert beats.timeline.current_pattern_beat_index == 0
    assert beats.timeline._ticks_count == 0


def test_reset_beat_progress_reaches_timeline(wired, qapp):
    """Сброс прогресса бита из окна обнуляет счётчик тиков."""
    _, window, beats = wired
    beats.timeline.tick()
    beats.timeline.tick()
    assert beats.timeline._ticks_count != 0

    window.reset_beat_progress()
    qapp.processEvents()

    assert beats.timeline._ticks_count == 0
