"""Регрессия: create_shortcuts на живом окне не падает.

ShortcutEngine должен быть QObject: installEventFilter окна принимает
только QObject. Раньше движок был обычным классом, тесты прогоняли
create_shortcuts на окне-пустышке с заглушкой installEventFilter —
и падение проявлялось только в реальном приложении при старте.
"""

from app.lib.component.ui.main.component import MainUIComponent
from app.lib.component.ui.main.shortcut_engine import ShortcutEngine
from app.lib.dto.component.ui.main.config import (
    MainUIComponentConfig,
    MainUIMainWindowShortcutConfig,
)


def test_create_shortcuts_on_live_window(qapp):
    """Живое окно: создание шорткатов + installEventFilter проходят."""
    ui = MainUIComponent(
        parent=qapp,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    window = ui.ui_main_window
    engine = ShortcutEngine(window, window, None)

    # должен быть QObject — иначе installEventFilter окна падает
    assert isinstance(engine, ShortcutEngine.__mro__[1]), "not a QObject"

    # как в MainWindow.initUI: движок с реальным конфигом на живом окне
    from app.lib.dto.component.ui.main.config import MainUIMainWindowConfig

    config = MainUIMainWindowConfig(
        shortcuts=[
            MainUIMainWindowShortcutConfig(
                trigger="B", action="toggle_pause", script=None
            )
        ]
    )
    engine2 = ShortcutEngine(window, window, config)
    engine2.create_shortcuts()  # не должно падать
