"""Cancel (Esc / StandardKey.Cancel) в форме метаданных закрывает форму.

Регрессия: форма метаданных (теги + оценка) размещается в dock-панели или в
секции оверлея и является ребёнком главного окна, поэтому нажатие в ней
считалось «своим» и уходило в cancel_action — полный экран выключался, а
форма оставалась.

Правило — по действию, а не по клавише: пока форма видна, ``cancel_action``
закрывает её (панель снимается, форма оверлея скрывается), полный экран
остаётся. В поле ввода отмена срабатывает, если клавиша не печатает символ
(Esc, F-клавиши), — буква продолжает набираться, даже если назначена на
отмену.
"""

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QEvent, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QKeyEvent

from app.lib.component.ui.main.form_panels import SlideMetadataForm
from app.lib.component.ui.main.main_window import MainWindow
from app.lib.component.ui.main.shortcut_engine import ShortcutEngine
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.ui.main.config import (
    MainUIComponentConfig,
    MainUIMainWindowConfig,
    MainUIMainWindowShortcutConfig,
    MainUIWidgetType,
)

_OVERLAY = {
    "layout": {
        "type": "grid",
        "rows": [{"stretch_factor": 1, "row": 0}],
        "columns": [{"stretch_factor": 1, "column": 0}],
        "areas": [
            {"name": "corner", "row": 0, "column": 0, "layout": {"type": "vbox"}}
        ],
    },
    "widgets": [{"type": "slide_metadata_form", "area": "corner"}],
}

_DOCKS = {"widgets": [{"type": "slide_metadata_form", "area": "right"}]}


def _load_window(main_window: dict) -> MainWindow:
    """MainWindow, конфиг которого прогнан через marshmallow-схему."""
    component: dict = {"name": "ui", "type": "ui_main", "main_window": main_window}
    config = MainUIComponentConfigSchema().load(component)
    assert isinstance(config, MainUIComponentConfig)
    assert config.main_window is not None
    return MainWindow(config=config.main_window)


def _cancel_engine(
    window: MainWindow, trigger: str = "StandardKey.Cancel"
) -> ShortcutEngine:
    """Движок с одним шорткатом ``trigger`` → cancel_action (как в конфиге)."""
    engine = ShortcutEngine(
        window,
        window,
        MainUIMainWindowConfig(
            shortcuts=[
                MainUIMainWindowShortcutConfig(
                    trigger=trigger, action="cancel_action", script=None
                )
            ]
        ),
    )
    engine.create_shortcuts()
    return engine


def _press(qapp, target, key, text: str = "") -> None:
    """Нажатие клавиши через реальный путь доставки Qt (QApplication.notify)."""
    qapp.notify(
        target,
        QKeyEvent(
            QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text
        ),
    )


@pytest.fixture()
def dock_window(qapp):
    """Окно с формой метаданных в dock-панели, движком Esc и полным экраном."""
    window = _load_window({"docks": _DOCKS})
    _cancel_engine(window)
    window.show()
    qapp.processEvents()
    window.enter_fullscreen_panels()
    qapp.processEvents()
    yield window
    window.deleteLater()


def test_esc_closes_form_panel_and_keeps_fullscreen(dock_window, qapp):
    """Esc в форме dock-панели убирает панель, полный экран остаётся."""
    window = dock_window
    form = window.slide_metadata_form_widget
    assert isinstance(form, SlideMetadataForm)
    assert "slide_metadata_form" in window.docks

    _press(qapp, form._rate_combo, Qt.Key.Key_Escape)

    assert "slide_metadata_form" not in window.docks, "форма должна быть закрыта"
    assert window.fullscreen_controller.is_fullscreen, "Esc не должен выходить"
    assert window.slide_metadata_form_widget is None
    docks_config = window.config.docks
    assert docks_config is not None
    assert all(
        MainUIWidgetType.SLIDE_METADATA_FORM not in group.widgets
        for panel in docks_config.panels
        for group in panel.tabs
    ), "форма снимается и из конфига — вернуть можно меню «Панели»"


def test_esc_after_form_closed_exits_fullscreen(dock_window, qapp):
    """Второй Esc (форма уже закрыта) снова выходит из полного экрана."""
    window = dock_window
    form = window.slide_metadata_form_widget
    assert isinstance(form, SlideMetadataForm)
    _press(qapp, form._rate_combo, Qt.Key.Key_Escape)
    assert window.fullscreen_controller.is_fullscreen

    view = window.display_view()
    assert view is not None
    _press(qapp, view, Qt.Key.Key_Escape)

    assert not window.fullscreen_controller.is_fullscreen


def test_esc_in_form_field_closes_form(dock_window, qapp):
    """Esc в поле ввода формы закрывает форму: отмена не набирает текст."""
    window = dock_window
    form = window.slide_metadata_form_widget
    assert isinstance(form, SlideMetadataForm)
    edit = form._tags_widget.line_edit
    edit.setFocus()
    qapp.processEvents()

    _press(qapp, edit, Qt.Key.Key_Escape)

    assert "slide_metadata_form" not in window.docks, "Esc в поле закрывает форму"
    assert window.fullscreen_controller.is_fullscreen


def test_cancel_bound_to_f_key_closes_form_in_field(qapp):
    """Отмена на F2 (не Esc) закрывает форму из поля ввода — правило по действию."""
    window = _load_window({"docks": _DOCKS})
    _cancel_engine(window, trigger="F2")
    window.show()
    qapp.processEvents()
    window.enter_fullscreen_panels()
    qapp.processEvents()
    try:
        form = window.slide_metadata_form_widget
        assert isinstance(form, SlideMetadataForm)
        edit = form._tags_widget.line_edit
        edit.setFocus()
        qapp.processEvents()

        _press(qapp, edit, Qt.Key.Key_F2)

        assert "slide_metadata_form" not in window.docks
        assert window.fullscreen_controller.is_fullscreen
    finally:
        window.deleteLater()


def test_letter_bound_to_cancel_still_types_in_field(dock_window, qapp):
    """Буква, назначенная на отмену, в поле ввода набирается, а не отменяет."""
    window = dock_window
    window._shortcut_engine.set_config(
        MainUIMainWindowConfig(
            shortcuts=[
                MainUIMainWindowShortcutConfig(
                    trigger="Q", action="cancel_action", script=None
                )
            ]
        )
    )
    window._shortcut_engine.create_shortcuts()
    form = window.slide_metadata_form_widget
    assert isinstance(form, SlideMetadataForm)
    edit = form._tags_widget.line_edit
    edit.setFocus()
    qapp.processEvents()

    _press(qapp, edit, Qt.Key.Key_Q, text="q")

    assert "slide_metadata_form" in window.docks, "буква в поле не отменяет"
    assert edit.text() == "q"

    # вне поля ввода (фокус на списке оценки) та же клавиша — отмена
    form._rate_combo.setFocus()
    qapp.processEvents()
    _press(qapp, form._rate_combo, Qt.Key.Key_Q, text="q")
    assert "slide_metadata_form" not in window.docks
    assert window.fullscreen_controller.is_fullscreen


def test_esc_hides_form_in_overlay_and_keeps_fullscreen(qapp):
    """Форма в оверлее по Esc скрывается; конфиг оверлея не меняется."""
    window = _load_window({"overlay": _OVERLAY})
    _cancel_engine(window)
    window.show()
    qapp.processEvents()
    window.enter_fullscreen_clean()
    qapp.processEvents()
    try:
        form = window.slide_metadata_form_widget
        assert isinstance(form, SlideMetadataForm)
        assert form.isVisible()

        _press(qapp, form, Qt.Key.Key_Escape)

        assert not form.isVisible(), "форма оверлея должна скрыться"
        assert window.fullscreen_controller.is_fullscreen
    finally:
        window.deleteLater()


def test_esc_without_form_exits_fullscreen(qapp):
    """Без размещённой формы Esc выходит из полного экрана, как раньше."""
    window = _load_window({})
    _cancel_engine(window)
    window.show()
    qapp.processEvents()
    window.enter_fullscreen_clean()
    qapp.processEvents()
    try:
        view = window.display_view()
        assert view is not None
        _press(qapp, view, Qt.Key.Key_Escape)
        assert not window.fullscreen_controller.is_fullscreen
    finally:
        window.deleteLater()
