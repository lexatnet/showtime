"""Тесты GeometryMemo: восстановление геометрии диалога между показами.

exec() в тестах не запускается (модальный цикл заблокирует pytest) —
геометрия проверяется напрямую через restore/remember, а для
run_dialog_with_geometry exec мокается.
"""

from unittest.mock import patch

from app.lib.component.ui.common.geometry_memo import GeometryMemo
from app.lib.component.ui.common.geometry_memo import (
    run_dialog_with_geometry,
)
from app.lib.component.ui.config_editor.component_form import ComponentEditDialog


def _make_dialog(qapp, size):
    dialog = ComponentEditDialog({"name": "bs", "type": "beats_stream_timeline"})
    dialog.resize(*size)
    return dialog


def test_geometry_memo_restores_size_between_dialogs(qapp):
    memo = GeometryMemo()

    first = _make_dialog(qapp, (620, 480))
    memo.remember(first)
    assert memo._data is not None

    # Второй диалог получает размер первого
    second = _make_dialog(qapp, (400, 300))
    memo.restore(second)
    assert second.size().width() == 620
    assert second.size().height() == 480


def test_geometry_memo_restore_without_data_is_noop(qapp):
    memo = GeometryMemo()
    dialog = _make_dialog(qapp, (400, 300))
    memo.restore(dialog)
    assert dialog.size().width() == 400


def test_run_dialog_with_geometry_restores_and_remembers(qapp):
    memo = GeometryMemo()
    memo.remember(_make_dialog(qapp, (620, 480)))

    dialog = _make_dialog(qapp, (400, 300))
    with (
        patch.object(
            ComponentEditDialog, "exec", lambda self: 1, create=True
        ),
    ):
        code = run_dialog_with_geometry(dialog, memo)
    assert code == 1
    assert dialog.size().width() == 620
