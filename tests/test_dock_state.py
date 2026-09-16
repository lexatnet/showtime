"""Тесты этапа A3: saveState/restoreState раскладки доков (roundtrip)."""

import base64

import pytest

from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema

_OVERLAY = {
    "layout": {
        "type": "grid",
        "rows": [{"stretch_factor": 1, "row": 0}],
        "columns": [{"stretch_factor": 1, "column": 0}],
        "areas": [
            {"name": "corner", "row": 0, "column": 0, "layout": {"type": "vbox"}}
        ],
    },
    "widgets": [{"type": "slides_stream_info", "area": "corner"}],
}


def _load_window(main_window: dict) -> MainWindow:
    component: dict = {"name": "ui", "type": "ui_main", "main_window": main_window}
    config = MainUIComponentConfigSchema().load(component)
    assert config.main_window is not None
    return MainWindow(config=config.main_window)


@pytest.fixture()
def window(qapp):
    """Окно с двумя доками (левый + нижний)."""
    w = _load_window(
        {
            "overlay": _OVERLAY,
            "docks": {
                "widgets": [
                    {"type": "bpm_info", "area": "left"},
                    {"type": "beat_info", "area": "bottom"},
                ]
            },
        }
    )
    w.show()
    yield w
    w.deleteLater()


class TestDockStateRoundtrip:
    def test_save_returns_base64(self, window, qapp):
        qapp.processEvents()
        state = window.collect_dock_state()
        assert state is not None
        base64.b64decode(state, validate=True)  # не падает — валидный base64

    def test_save_without_docks_is_none(self, qapp):
        window = _load_window({"overlay": _OVERLAY})
        assert window.collect_dock_state() is None
        window.deleteLater()

    def test_restore_roundtrip_layout_moves(self, window, qapp):
        """save на окне с изменённой раскладкой -> restore воспроизводит её."""
        qapp.processEvents()
        # плавающая панель + перенос beat_info направо
        window.docks["bpm_info"].setFloating(True)
        window.docks["beat_info"].setFloating(True)
        qapp.processEvents()
        saved = window.collect_dock_state()
        assert saved is not None

        window2 = _load_window(
            {
                "overlay": _OVERLAY,
                "docks": {
                    "widgets": [
                        {"type": "bpm_info", "area": "right"},
                        {"type": "beat_info", "area": "top"},
                    ]
                },
            }
        )
        window2.show()
        qapp.processEvents()
        window2.restoreState(base64.b64decode(saved))
        qapp.processEvents()
        assert window2.docks["bpm_info"].isFloating()
        assert window2.docks["beat_info"].isFloating()
        window2.deleteLater()

    def test_restore_from_config_at_startup(self, qapp):
        """dock_state из конфига применяется при построении окна."""
        source = _load_window(
            {
                "docks": {
                    "widgets": [{"type": "bpm_info", "area": "bottom"}],
                }
            }
        )
        source.show()
        source.docks["bpm_info"].setFloating(True)
        saved = source.collect_dock_state()
        assert saved is not None
        source.deleteLater()

        window2 = _load_window(
            {
                "docks": {
                    "widgets": [{"type": "bpm_info", "area": "left"}],
                    "dock_state": saved,
                }
            }
        )
        window2.show()
        qapp.processEvents()
        assert window2.docks["bpm_info"].isFloating()
        window2.deleteLater()

    def test_garbage_dock_state_keeps_default_layout(self, qapp):
        """Мусорный dock_state: restoreState False -> дефолтная раскладка."""
        window = _load_window(
            {
                "docks": {
                    "widgets": [{"type": "bpm_info", "area": "left"}],
                    "dock_state": "!!!not base64!!!",
                }
            }
        )
        window.show()
        qapp.processEvents()
        assert set(window.docks) == {"bpm_info"}
        assert not window.docks["bpm_info"].isFloating()
        window.deleteLater()

    def test_close_event_writes_state_to_config(self, window, qapp):
        """closeEvent сохраняет dock_state/overlay_visible в DTO конфига."""
        qapp.processEvents()
        assert window.config is not None
        assert window.config.docks is not None
        window.docks["bpm_info"].setFloating(True)
        window.toggle_overlay()  # оверлей скрыт ДО close
        qapp.processEvents()
        window.close()
        assert window.config.docks.dock_state is not None
        assert window.config.docks.overlay_visible is False

    def test_close_event_without_docks_is_noop(self, qapp):
        window = _load_window({"overlay": _OVERLAY})
        window.close()  # не падает
        window.deleteLater()
