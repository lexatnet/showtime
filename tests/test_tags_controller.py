"""Тесты TagsController: делегирование диалогов и пауза на время диалога.

Диалог не открывается в offscreen-тесте интерактивно; проверяем:
- окно с метаданными делегирует в контроллер (состояние паузы меняется);
- окно без метаданных не ставит паузу и не открывает диалог;
- подсказки копятся в контроллере, окно их читает.
"""

import pytest

from app.lib.component.ui.main.component import MainUIComponent
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.ui.main.config import MainUIComponentConfig
from app.lib.component.ui.main.status import Status


@pytest.fixture
def ui(qapp):
    """UI-компонент с окном; фиксстура держит ссылку весь тест."""
    return MainUIComponent(
        parent=None,
        config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )


def test_show_tags_dialog_without_metadata_no_pause(ui):
    """Без метаданных: предупреждение, пауза не ставится, диалог не открыт."""
    window = ui.ui_main_window
    window.show_tags_dialog()
    assert window.status is Status.IDLE
    assert window.tags_suggestions == []


def test_tags_controller_pause_on_toggles_pause_signal(ui):
    """pause_on контроллера эмитит toggle_pause окна (как раньше из окна)."""
    window = ui.ui_main_window
    controller = window._tags_controller
    window.status = Status.IN_PROGRESS  # не пауза — иначе toggle не нужен

    toggles: list[bool] = []
    window.signal_toggle_pause.connect(lambda: toggles.append(True))

    with controller.pause_on():
        pass

    assert len(toggles) == 2  # пауза + возврат


def test_suggestions_accumulate_through_window(ui):
    """Подсказки копятся в контроллере и видны из окна без дублей."""
    window = ui.ui_main_window
    window._tags_controller._suggestions.add(["animal.mammal"])
    window._tags_controller._suggestions.add(["animal.mammal"])
    assert window.tags_suggestions == ["animal", "animal.mammal"]


def test_on_all_tags_loads_base_suggestions(ui):
    """on_all_tags окна передаёт теги хранилища в контроллер."""
    window = ui.ui_main_window
    window._tags_controller._suggestions.add(["recent"])
    window.on_all_tags(["old.a", "recent"])
    assert window.tags_suggestions == ["recent", "old", "old.a"]


def test_metadata_all_tags_signal_delivers_to_window(ui):
    """Сигнал all_tags канала доходит до окна (сквозной)."""
    from app.lib.channel.metadata_control import AllTagsResponse

    ui.ui_main_window  # создать окно и канал
    ui.metadata_control_channel.signal_all_tags.emit(AllTagsResponse(tags=["x.y"]))
    assert ui.ui_main_window.tags_suggestions == ["x", "x.y"]
