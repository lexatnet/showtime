"""Регрессия: хоткеи при фокусе на QGraphicsView (display).

Две ловушки, из-за которых стрелки не работали:
1. eventFilter на окне не видит KeyPress, отправленные напрямую виджету
   в фокусе (QGraphicsView), — фильтр должен стоять на QApplication.
2. Стрелки — встроенные QShortcut-ы скроллинга scroll-area: Qt шлёт
   ShortcutOverride, который scroll-area принимает, и KeyPress не
   доходит. Движок должен accept-ать ShortcutOverride для своих клавиш.
"""

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QEvent, Qt

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QKeyEvent

from app.lib.component.ui.main.component import MainUIComponent
from app.lib.component.ui.main.shortcut_engine import ShortcutEngine
from app.lib.dto.component.ui.main.config import (
    MainUIComponentConfig,
    MainUIMainWindowConfig,
    MainUIMainWindowShortcutConfig,
)


@pytest.fixture
def env(qapp):
    """Живое окно + движок со стрелками + focus на QGraphicsView."""
    ui = MainUIComponent(
        parent=qapp,
        component_config=MainUIComponentConfig(
            name="ui", type="ui_main", main_window=None  # type: ignore[arg-type]
        ),
    )
    window = ui.ui_main_window
    # фиксация вызовов через сигналы окна: callback'и шорткатов биндятся на
    # методы окна в create_shortcuts (подмена методов позже не действует)
    calls: list[str] = []
    window.signal_display_next_slide.connect(lambda: calls.append("next"))
    window.signal_display_previous_slide.connect(lambda: calls.append("prev"))
    window.signal_toggle_pause.connect(lambda: calls.append("pause"))

    # cancel_action биндится на метод окна при create_shortcuts — подменяем
    # его ДО сборки дерева, чтобы видеть вызовы через calls
    window.cancel_action = lambda: calls.append("cancel")

    config = MainUIMainWindowConfig(
        shortcuts=[
            MainUIMainWindowShortcutConfig(trigger=trigger, action=action, script=None)
            for trigger, action in (
                ("Right", "display_next_slide"),
                ("Left", "display_previous_slide"),
                ("Space", "toggle_pause"),
                ("B", "tap_tempo"),
                ("StandardKey.Cancel", "cancel_action"),
            )
        ]
    )
    engine = ShortcutEngine(window, window, config)
    engine.create_shortcuts()

    from PySide6.QtWidgets import (  # pylint: disable=import-outside-toplevel
        QGraphicsView,
    )

    views = window.findChildren(QGraphicsView)
    assert views, "display view not found"
    views[0].setFocus()
    assert window.focusWidget() is not window, "focus must be on the view"
    return window, views[0], calls


def _press(qapp, target, key):
    event = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
    qapp.notify(target, event)  # реальный путь доставки Qt


def test_arrows_work_with_focus_on_view(env, qapp):
    """Right/Left при фокусе на view доходят до actions окна."""
    _, view, calls = env

    _press(qapp, view, Qt.Key.Key_Right)
    _press(qapp, view, Qt.Key.Key_Left)

    assert calls == ["next", "prev"]


def test_letters_still_work_with_focus_on_view(env, qapp):
    """Space не сломан глобальным фильтром и ShortcutOverride-логикой."""
    _, view, calls = env

    _press(qapp, view, Qt.Key.Key_Space)

    assert calls == ["pause"]


def test_shortcut_override_accepted_for_own_keys(env, qapp):
    """ShortcutOverride для своих клавиш принимается (гасит scroll-shortcut)."""
    _, view, _ = env
    event = QKeyEvent(
        QEvent.Type.ShortcutOverride, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier
    )
    qapp.notify(view, event)
    assert event.isAccepted()


def test_escape_in_dialog_does_not_reach_window_action(env, qapp):
    """Esc в модальном диалоге не срабатывает как шорткат окна.

    Регрессия: фильтр на QApplication видел нажатия диалога рейтинга/тегов,
    и Esc вместо закрытия диалога вызывал cancel_action — полный экран
    выключался, а диалог оставался.
    """
    # pylint: disable-next=import-outside-toplevel
    from PySide6.QtWidgets import QDialog, QLabel

    window, view, calls = env
    window.show()
    qapp.processEvents()
    window.enter_fullscreen_clean()
    qapp.processEvents()
    assert window.fullscreen_controller.is_fullscreen

    dialog = QDialog(window)
    label = QLabel("in dialog", dialog)
    dialog.show()
    qapp.processEvents()

    _press(qapp, label, Qt.Key.Key_Escape)
    assert calls == [], "Esc в диалоге не должен уходить в шорткат окна"
    assert window.fullscreen_controller.is_fullscreen

    dialog.close()
    # вне диалога Esc по-прежнему выходит из полного экрана
    _press(qapp, view, Qt.Key.Key_Escape)
    assert calls == ["cancel"]


def test_escape_in_floating_dock_still_works(env, qapp):
    """Откреплённая dock-панель — часть показа: её нажатия ловит движок.

    Исключение по окну-адресату не должно глушить шорткаты в плавающих
    панелях (их parentWidget — главное окно).
    """
    # pylint: disable-next=import-outside-toplevel
    from PySide6.QtWidgets import QDockWidget, QLabel

    window, _view, calls = env
    dock = QDockWidget("panel", window)
    label = QLabel("in dock", dock)
    dock.setWidget(label)
    dock.setFloating(True)
    dock.show()
    qapp.processEvents()

    _press(qapp, label, Qt.Key.Key_Space)
    assert calls == ["pause"]


def test_key_delivered_to_dialog_window_does_not_fire(env, qapp):
    """Нажатие, адресованное QWindow диалога, не срабатывает как шорткат.

    Регрессия: платформа отдаёт KeyPress СНАЧАЛА в QWindow окна (диалога
    тоже), и не-виджетовый адресат считался главным окном — буквы и Space
    съедались в формах редактора конфига («добавить компонент», имя
    компонента) ещё до доставки полю ввода.
    """
    # pylint: disable-next=import-outside-toplevel
    from PySide6.QtWidgets import QDialog, QLineEdit, QVBoxLayout

    window, _view, calls = env
    window.show()
    qapp.processEvents()

    dialog = QDialog(window)
    edit = QLineEdit(dialog)
    QVBoxLayout(dialog).addWidget(edit)
    dialog.show()
    edit.setFocus()
    qapp.processEvents()

    handle = dialog.windowHandle()
    assert handle is not None
    _press(qapp, handle, Qt.Key.Key_B)
    _press(qapp, handle, Qt.Key.Key_Space)

    assert calls == [], "нажатие в окне диалога не должно срабатывать как шорткат"
    dialog.close()


def test_key_in_main_window_line_edit_does_not_fire(env, qapp):
    """Буква в поле ввода главного окна не срабатывает ни на одной доставке.

    Регрессия: необработанный KeyPress всплывает от поля к родителю, и
    движок видел его второй раз с адресатом-окном (без текстового
    контекста) — буква превращалась в шорткат при заполнении форм.
    """
    # pylint: disable-next=import-outside-toplevel
    from PySide6.QtWidgets import QLineEdit

    window, view, calls = env
    window.show()
    qapp.processEvents()

    edit = QLineEdit(window)
    edit.show()
    edit.setFocus()
    qapp.processEvents()

    handle = window.windowHandle()
    assert handle is not None
    # Space: в фикстуре он привязан к toggle_pause (записывается в calls)
    _press(qapp, edit, Qt.Key.Key_Space)
    _press(qapp, handle, Qt.Key.Key_Space)
    _press(qapp, window, Qt.Key.Key_Space)  # всплытие необработанного KeyPress

    assert calls == [], "в поле ввода главного окна клавиша должна набираться"

    edit.deleteLater()
    qapp.processEvents()
    view.setFocus()
    qapp.processEvents()
    _press(qapp, view, Qt.Key.Key_Space)
    assert calls == ["pause"], "вне поля ввода шорткат по-прежнему работает"


def test_letters_typeable_in_line_edit(env, qapp):
    """Фокус в QLineEdit: одиночная буква не перехватывается шорткатом.

    Регрессия: в конфиг-редакторе «B» и «Space» съедались глобальным
    фильтром — букву нельзя было набрать. Без Ctrl/Alt/Meta в текстовом
    поле шорткат не срабатывает, клавиша доходит в поле.
    """
    # pylint: disable-next=import-outside-toplevel
    from PySide6.QtWidgets import QLineEdit

    window, view, calls = env
    edit = QLineEdit(window)
    edit.show()
    edit.setFocus()

    _press(qapp, edit, Qt.Key.Key_B)
    # offscreen-поле без системного фокуса текст не вставляет — важен
    # именно «шорткат не съел клавишу»: ни одного вызова действия
    assert calls == [], "letter must reach the line edit, not trigger"

    # вне поля ввода шорткат по-прежнему работает
    edit.clearFocus()
    view.setFocus()
    _press(qapp, view, Qt.Key.Key_Space)
    assert calls == ["pause"]
