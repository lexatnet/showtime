"""Тесты TagsController: делегирование диалогов и пауза на время диалога.

Диалог не открывается в offscreen-тесте интерактивно; проверяем:
- окно с метаданными делегирует в контроллер (состояние паузы меняется);
- окно без метаданных не ставит паузу и не открывает диалог;
- подсказки копятся в контроллере, окно их читает.
"""

import pytest

from app.lib.component.ui.main.component import MainUIComponent
from app.lib.component.ui.main.status import Status
from app.lib.dto.component.metadata.metadata import Metadata
from app.lib.dto.component.ui.main.config import MainUIComponentConfig


@pytest.fixture
def ui(qapp):
    """UI-компонент с окном; фиксстура держит ссылку весь тест."""
    return MainUIComponent(
        parent=None,
        component_config=MainUIComponentConfig(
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


def test_second_vote_does_not_open_second_dialog(ui, monkeypatch):
    """Повторный вызов при открытом диалоге не создаёт второй (синглтон)."""
    from PySide6.QtWidgets import QDialog

    import app.lib.component.ui.main.tags_controller as tags_module

    window = ui.ui_main_window
    window.set_slide_metadata(Metadata(id="a.png"))

    opened = []

    def fake_run(dialog, memo):  # сигнатура run_dialog_with_geometry
        opened.append(dialog)
        if len(opened) == 1:
            # как второй шорткат при уже открытом диалоге
            window.vote_slide()
            window.show_tags_dialog()
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(tags_module, "run_dialog_with_geometry", fake_run)

    window.vote_slide()
    assert len(opened) == 1, "должен существовать только один диалог"


def test_vote_result_discarded_when_slide_changed(ui, monkeypatch):
    """Смена слайда во время диалога: оценка не пишется в метаданные."""
    from PySide6.QtWidgets import QDialog

    import app.lib.component.ui.main.tags_controller as tags_module

    window = ui.ui_main_window
    first = Metadata(id="a.png")
    window.set_slide_metadata(first)
    pushed: list[Metadata] = []
    window.signal_set_slide_metadata.connect(pushed.append)

    def fake_run(dialog, memo):
        # слайд переключили, пока диалог был открыт
        window.set_slide_metadata(Metadata(id="b.png"))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(tags_module, "run_dialog_with_geometry", fake_run)

    window.vote_slide()
    assert pushed == []
    assert first.rate == 0


def test_tags_dialog_closes_when_slide_changes(ui, qapp):
    """Открытый диалог закрывается сам, когда окно переходит на другой слайд."""
    # pylint: disable-next=import-outside-toplevel
    from PySide6.QtCore import QTimer

    window = ui.ui_main_window
    window.set_slide_metadata(Metadata(id="a.png"))
    events: list[str] = []

    def change_slide():
        events.append("change")
        window.set_slide_metadata(Metadata(id="b.png"))

    def watchdog():
        # Страховка от зависания: валим тест, только если диалог ещё открыт.
        # Таймер 5000 мс может сработать уже после штатного закрытия (полный
        # прогон под нагрузкой медленнее) — тогда он ничего не значит и не
        # должен портить events: иначе проверка ловит не регрессию, а
        # собственную задержку.
        active = qapp.activeModalWidget()
        if active is not None:
            events.append("watchdog")
            active.reject()

    QTimer.singleShot(0, change_slide)
    QTimer.singleShot(5000, watchdog)
    window.show_tags_dialog()
    assert events == ["change"], "диалог должен закрыться сменой слайда"


def test_dialog_not_shown_when_slide_changed_before_open(ui, qapp):
    """Гонка: слайд сменился между проверкой и показом — диалог не открывается.

    Воспроизводит порядок, когда смена метаданных доходит до контроллера,
    пока он ещё создаёт диалог (восстановление геометрии, setFocus, пауза):
    показывать диалог для чужого слайда нельзя — его некому закрыть.
    """
    # pylint: disable-next=import-outside-toplevel
    from PySide6.QtWidgets import QDialog

    window = ui.ui_main_window
    window.set_slide_metadata(Metadata(id="b.png"))
    stale = Metadata(id="a.png")

    controller = window._tags_controller
    dialog = QDialog(window)
    code = controller._run_dialog(dialog, stale, controller._geometry)

    assert code == QDialog.DialogCode.Rejected
    assert not dialog.isVisible()
    assert qapp.activeModalWidget() is None


def test_escape_closes_tags_dialog_and_keeps_fullscreen(ui, qapp):
    """Esc в диалоге тегов закрывает диалог, а не полный экран.

    После закрытия диалога Esc снова обслуживает шорткат окна (выход из
    полного экрана) — проверяется здесь же продолжением сценария.
    """
    # pylint: disable-next=import-outside-toplevel
    from PySide6.QtCore import QEvent, Qt, QTimer

    # pylint: disable-next=import-outside-toplevel
    from PySide6.QtGui import QKeyEvent

    from app.lib.component.ui.main.shortcut_engine import ShortcutEngine
    from app.lib.dto.component.ui.main.config import (
        MainUIMainWindowConfig,
        MainUIMainWindowShortcutConfig,
    )

    window = ui.ui_main_window
    window.set_slide_metadata(Metadata(id="a.png"))
    engine = ShortcutEngine(
        window,
        window,
        MainUIMainWindowConfig(
            shortcuts=[
                MainUIMainWindowShortcutConfig(
                    trigger="StandardKey.Cancel", action="cancel_action", script=None
                )
            ]
        ),
    )
    engine.create_shortcuts()
    window.show()
    qapp.processEvents()
    window.enter_fullscreen_clean()
    qapp.processEvents()

    events: list[str] = []

    def send_esc() -> None:
        dialog = qapp.activeModalWidget()
        events.append(type(dialog).__name__ if dialog is not None else "none")
        if dialog is not None:
            qapp.notify(
                dialog,
                QKeyEvent(
                    QEvent.Type.KeyPress,
                    Qt.Key.Key_Escape,
                    Qt.KeyboardModifier.NoModifier,
                ),
            )
        QTimer.singleShot(5000, watchdog)

    def watchdog() -> None:
        events.append("watchdog")
        active = qapp.activeModalWidget()
        if active is not None:
            active.reject()

    try:
        QTimer.singleShot(0, send_esc)
        window.show_tags_dialog()
        assert events == ["TagsInputDialog"], "диалог должен быть и закрыться"
        assert window.fullscreen_controller.is_fullscreen, "Esc не должен был выйти"

        # диалог закрыт — Esc снова выходит из полного экрана
        qapp.notify(
            qapp.focusWidget() or window,
            QKeyEvent(
                QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier
            ),
        )
        assert not window.fullscreen_controller.is_fullscreen
    finally:
        qapp.removeEventFilter(engine)


def test_metadata_all_tags_signal_delivers_to_window(ui):
    """Сигнал all_tags канала доходит до окна (сквозной)."""
    from app.lib.channel.metadata_control import AllTagsResponse

    ui.ui_main_window  # создать окно и канал
    ui.metadata_control_channel.signal_all_tags.emit(AllTagsResponse(tags=["x.y"]))
    assert ui.ui_main_window.tags_suggestions == ["x", "x.y"]
