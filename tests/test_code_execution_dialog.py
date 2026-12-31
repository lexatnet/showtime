"""Диалог «Code execution», пункт меню и суффикс заголовка.

Стор подменён временным файлом (``tmp_path``), решение пишется и читается
главным образом через сам диалог: проверяется контракт «кнопки меняют только
стор, эффект со следующего запуска».
"""

import pytest

from app.lib.code_policy import CodePolicy
from app.lib.component.ui.main.code_execution_dialog import (
    CodeExecutionDialog,
    next_launch_text,
    run_state_text,
)
from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.config.consent_store import (
    DECISION_ALLOW,
    DECISION_DENY,
    ConsentStore,
)

MANIFEST = ["  hook.py  (11 B)", "  controller.py  (20 B)"]


def make_policy(reason: str, *, restricted: bool = False, fingerprint="fp-1"):
    """Политика с заданной причиной (другие поля для диалога не важны)."""
    return CodePolicy(
        allow_files=not restricted,
        allow_scripts=True,
        fingerprint=fingerprint,
        reason=reason,
    )


# ---------------------------------------------------------------------
# тексты состояний


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("no code", "no code files"),
        ("--no-scripts", "scripts disabled (--no-scripts)"),
        ("--allow-code", "allowed (--allow-code)"),
        ("trusted location", "allowed (trusted location)"),
        ("remembered allow", "allowed (remembered decision)"),
        ("remembered deny", "restricted (remembered decision)"),
        ("consent granted", "allowed (confirmed this run)"),
        ("consent declined", "restricted (declined this run)"),
        ("something new", "something new"),
    ],
)
def test_run_state_text(reason, expected):
    """Причина политики переводится в подпись; неизвестная — как есть."""
    assert run_state_text(make_policy(reason)) == expected


@pytest.mark.parametrize(
    ("decision", "expected"),
    [
        (DECISION_ALLOW, "allowed (remembered decision)"),
        (DECISION_DENY, "restricted (remembered decision)"),
        (None, "not remembered: you will be asked"),
        ("maybe", "not remembered: you will be asked"),
    ],
)
def test_next_launch_text(decision, expected):
    """Решение из стора переводится в подпись «next launch»."""
    assert next_launch_text(decision) == expected


# ---------------------------------------------------------------------
# диалог


@pytest.fixture()
def store(tmp_path):
    return ConsentStore(tmp_path / "code-consent.json")


def make_dialog(store, policy=None, manifest=MANIFEST, config_path="/tmp/cfg.json"):
    """Диалог с заданным сторо́м и политикой."""
    return CodeExecutionDialog(
        policy if policy is not None else make_policy("remembered deny", restricted=True),
        manifest,
        store,
        config_path=config_path,
        app_version="9.9.9",
    )


def test_dialog_shows_run_and_next_state(store, qapp):
    """Строки состояния: «this run» из политики, «next launch» из стора."""
    dialog = make_dialog(store)
    assert dialog.run_text == "This run: restricted (remembered decision)"
    assert dialog.next_text == "Next launch: not remembered: you will be asked"
    store.remember("fp-1", DECISION_DENY, path="/tmp/cfg.json")
    dialog.refresh()
    assert dialog.next_text == "Next launch: restricted (remembered decision)"
    dialog.deleteLater()


def test_dialog_lists_code_files(store, qapp):
    """Манифест виден в диалоге построчно; пустой — «none»."""
    from PySide6.QtWidgets import QLabel

    dialog = make_dialog(store)
    label = dialog.findChild(QLabel, "code_files")
    assert label is not None
    assert "hook.py" in label.text() and "controller.py" in label.text()
    empty = make_dialog(store, manifest=[])
    assert empty.findChild(QLabel, "code_files").text() == "none"
    dialog.deleteLater()
    empty.deleteLater()


def test_allow_remembers_for_next_launch(store, qapp, tmp_path):
    """Allow пишет allow в стор; текущий запуск не меняется."""
    config_path = tmp_path / "cfg.json"
    dialog = make_dialog(
        store,
        make_policy("consent declined", restricted=True),
        config_path=str(config_path),
    )
    assert dialog.allow_button.isEnabled()
    dialog.allow_button.click()
    record = store.entries()[0]
    assert record.decision == DECISION_ALLOW
    assert record.fingerprint == "fp-1"
    assert record.paths == (str(config_path.resolve()),)
    assert record.app_version == "9.9.9"
    # текущий запуск остаётся отказом этого запуска
    assert "restricted (declined this run)" in dialog.run_text
    assert dialog.next_text == "Next launch: allowed (remembered decision)"
    assert dialog.status_text == "Remembered: allow (applies after restart)"
    assert dialog.forget_button.isEnabled()
    dialog.deleteLater()


def test_forget_removes_record(store, qapp):
    """Forget удаляет запись по отпечатку и возвращает «будет вопрос»."""
    store.remember("fp-1", DECISION_DENY, path="/tmp/cfg.json")
    dialog = make_dialog(store)
    assert dialog.forget_button.isEnabled()
    dialog.forget_button.click()
    assert store.entries() == []
    assert dialog.next_text == "Next launch: not remembered: you will be asked"
    assert dialog.status_text == "Decision forgotten (applies after restart)"
    assert not dialog.forget_button.isEnabled()
    dialog.deleteLater()


def test_forget_without_record_disabled(store, qapp):
    """Отзывать нечего — кнопка Forget неактивна и ничего не пишет."""
    dialog = make_dialog(store)
    assert not dialog.forget_button.isEnabled()
    dialog.forget()
    assert dialog.status_text == "No remembered decision to forget"
    assert store.entries() == []
    dialog.deleteLater()


def test_buttons_disabled_without_fingerprint(store, qapp):
    """Без отпечатка (кода нет / --no-scripts) обе кнопки неактивны."""
    dialog = make_dialog(
        store, make_policy("--no-scripts", fingerprint=None), manifest=[]
    )
    assert not dialog.allow_button.isEnabled()
    assert not dialog.forget_button.isEnabled()
    dialog.allow()
    assert store.entries() == []
    dialog.deleteLater()


def test_store_error_does_not_crash(store, qapp, monkeypatch):
    """Ошибка записи — строка статуса, а не исключение."""

    def boom(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(store, "remember", boom)
    dialog = make_dialog(store)
    dialog.allow()
    assert dialog.status_text.startswith("Could not save the decision: disk full")
    dialog.deleteLater()


# ---------------------------------------------------------------------
# суффикс заголовка и пункт меню


def make_window() -> MainWindow:
    """Окно без конфига компонента (политика и манифест выставляются тестом)."""
    config = MainUIComponentConfigSchema().load(
        {"name": "ui", "type": "ui_main", "main_window": {}}
    )
    assert config.main_window is not None
    window = MainWindow(config=config.main_window)
    return window


@pytest.fixture()
def window(qapp):
    w = make_window()
    w.show()
    qapp.processEvents()
    yield w
    w.deleteLater()


def test_title_suffix_only_when_restricted(window, qapp):
    """Суффикс «code disabled» — только у restricted-политики."""
    assert window.main_window_title == "Showtime(idle)"
    window.code_policy = make_policy("remembered deny", restricted=True)
    assert window.main_window_title == "Showtime(idle) — code disabled"
    assert window.windowTitle() == window.main_window_title
    window.code_policy = make_policy("remembered allow")
    assert window.main_window_title == "Showtime(idle)"
    assert window.windowTitle() == "Showtime(idle)"


def test_menu_item_absent_without_code(window, qapp):
    """Без кодовых файлов пункт не показывается."""
    from PySide6.QtWidgets import QMenu

    from app.lib.component.ui.main.context_menu import build_context_menu

    menu = QMenu()
    build_context_menu(window, menu)
    assert not [a for a in menu.actions() if a.objectName() == "code_execution_action"]
    menu.deleteLater()


def test_component_passes_policy_and_manifest(tmp_path, qapp):
    """UI-компонент пробрасывает политику и манифест в окно.

    Заголовок получает суффикс сразу после создания окна, хотя гейт согласия
    работает до окон и выставляет политику позже конструктора.
    """
    from PySide6.QtCore import QObject

    from app.lib.component.ui.main.component import MainUIComponent
    from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema

    class FakeAppConfig:
        config_file_path = str(tmp_path / "cfg.json")
        code_manifest = ["  hook.py  (11 B)"]
        code_policy = CodePolicy(
            allow_files=False,
            allow_scripts=True,
            fingerprint="fp-1",
            reason="remembered deny",
        )

    component_config = MainUIComponentConfigSchema().load(
        {"name": "ui", "type": "ui_main", "main_window": {}}
    )
    ui = MainUIComponent(
        QObject(), component_config=component_config, app_config=FakeAppConfig()
    )
    window = ui.ui_main_window
    assert window.code_manifest == ["  hook.py  (11 B)"]
    assert window.code_policy.restricted
    assert "code disabled" in window.windowTitle()
    window.deleteLater()


def test_menu_item_reports_remembered_deny(window, qapp, monkeypatch):
    """Запомненный отказ виден в тексте пункта; клик зовёт окно."""
    from PySide6.QtWidgets import QMenu

    from app.lib.component.ui.main.context_menu import build_context_menu

    window.code_manifest = list(MANIFEST)
    calls: list[int] = []
    monkeypatch.setattr(window, "show_code_execution_dialog", lambda: calls.append(1))

    menu = QMenu()
    build_context_menu(window, menu)
    action = next(
        a for a in menu.actions() if a.objectName() == "code_execution_action"
    )
    assert action.text() == "Code execution…"
    menu.deleteLater()

    window.code_policy = make_policy("remembered deny", restricted=True)
    menu = QMenu()
    build_context_menu(window, menu)
    action = next(
        a for a in menu.actions() if a.objectName() == "code_execution_action"
    )
    assert action.text() == "Code execution: disabled (remembered)…"
    action.trigger()
    assert calls == [1]
    menu.deleteLater()
