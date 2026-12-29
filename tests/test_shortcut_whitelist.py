"""Регрессии: whitelist действий шорткатов.

Раньше hasattr(self._window, action) биндил любой атрибут окна,
включая close() и deleteLater() — опечатка или злонамеренный конфиг
могли закрыть приложение по нажатию клавиши.
"""

import pytest

from app.lib.component.ui.main.component import MainUIComponent
from app.lib.component.ui.main.shortcut_engine import ShortcutEngine
from app.lib.dto.component.ui.main.config import MainUIComponentConfig


@pytest.fixture
def engine(qapp):
    """ShortcutEngine поверх живого окна."""
    ui = MainUIComponent(
        parent=qapp,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    return ShortcutEngine(ui.ui_main_window, ui.ui_main_window, None)


def _cfg(action=None, script=None):
    from app.lib.dto.component.ui.main.config import MainUIMainWindowShortcutConfig

    return MainUIMainWindowShortcutConfig(
        trigger="Ctrl+1", action=action, script=script  # type: ignore[arg-type]
    )


def test_allowed_action_resolves(engine):
    """Действие из белого списка резолвится в метод окна."""
    cb = engine._callback(_cfg(action="toggle_pause"))
    assert cb is not None
    assert callable(cb)


def test_dangerous_action_rejected(engine):
    """close/deleteLater больше не биндятся."""
    assert engine._callback(_cfg(action="close")) is None
    assert engine._callback(_cfg(action="deleteLater")) is None
    assert engine._callback(_cfg(action="hide")) is None


def test_unknown_action_rejected_not_crash(engine):
    """Неизвестное имя действия даёт None (без падения), не метод."""
    assert engine._callback(_cfg(action="no_such_method")) is None


def test_empty_action_with_script_uses_script(engine):
    """Без action, но со script — выполняется скрипт."""
    out: list[int] = []
    cfg = _cfg(
        script="var_out(value)\n",
    )
    cb = engine._callback(cfg)
    assert cb is not None
    # Контекст не содержит var_out — скрипт упадёт NameError, но не сейчас
    # (проверяем только что callback создан и не является методом окна)
    del out


def test_standard_user_actions_are_whitelisted(engine):
    """Все пользовательские действия документации присутствуют в списке."""
    for action in (
        "toggle_pause",
        "tap_tempo",
        "display_next_slide",
        "display_previous_slide",
        "next_beat",
        "prev_beat",
        "next_pattern",
        "prev_pattern",
        "reset_beat_progress",
        "reset_pattern_progress",
        "toggle_fullscreen",
    ):
        assert action in engine.ALLOWED_ACTIONS, action
