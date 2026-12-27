"""Тесты этапа A2: dock-режим MainWindow (структура окна и проброс состояний)."""

from fractions import Fraction

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QDockWidget

from app.lib.component.ui.main.component import MainUIComponent
from app.lib.component.ui.main.main_window import MainWindow
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.beats_stream.beat import Beat
from app.lib.dto.component.beats_stream.pattern_accent import PatternAccent
from app.lib.dto.component.beats_stream.pattern_part import PatternPart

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
    """MainWindow, конфиг которого прогнан через marshmallow-схему."""
    from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema

    config = MainUIComponentConfigSchema().load(
        {"name": "ui", "type": "ui_main", "main_window": main_window}
    )
    return MainWindow(config=config.main_window)


@pytest.fixture()
def window_with_docks(qapp):
    """Окно в dock-режиме (docks + оверлей одновременно)."""
    window = _load_window(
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
    yield window
    window.deleteLater()


@pytest.fixture()
def window_legacy(qapp):
    """Окно в старом режиме (без docks)."""
    window = _load_window({"overlay": _OVERLAY})
    yield window
    window.deleteLater()


class TestDockModeStructure:
    def test_display_is_central(self, window_with_docks):
        """Display и оверлей лежат в стеке центрального виджета."""
        assert (
            window_with_docks.central_widget.layout() is window_with_docks.main_layout
        )
        layout = window_with_docks.main_layout
        # StackAll: display (индекс 0) + overlay (индекс 1), видимы оба слоя
        assert layout.widget(0) is window_with_docks.display.view
        assert layout.widget(1) is window_with_docks.overlay

    def test_docks_created(self, window_with_docks):
        assert set(window_with_docks.docks) == {"bpm_info", "beat_info"}
        assert all(
            isinstance(dock, QDockWidget) for dock in window_with_docks.docks.values()
        )
        left = window_with_docks.docks["bpm_info"]
        assert window_with_docks.dockWidgetArea(left).name == "LeftDockWidgetArea"

    def test_overlay_still_over_display(self, window_with_docks):
        """Оверлей живёт одновременно с доками (в стеке над Display)."""
        assert window_with_docks.overlay is not None
        # в стеке: display + overlay
        assert window_with_docks.main_layout.count() == 2

    def test_registry_fields_filled_from_docks(self, window_with_docks):
        """Cast-поля проброса заполняются и из док-панелей."""
        assert window_with_docks.bpm_info_widget is not None
        assert window_with_docks.beat_info_widget is not None
        assert (
            window_with_docks.bpm_info_widget
            is window_with_docks._overlay_factory.widget_registry["bpm_info"]
        )

    def test_legacy_mode_without_docks(self, window_legacy):
        """Без docks структура прежняя: нет доков, оверлей как раньше."""
        assert window_legacy.docks == {}
        assert window_legacy.overlay is not None
        assert window_legacy.slides_stream_info_widget is not None
        assert window_legacy.bpm_info_widget is None


class TestDockModeStateDelivery:
    def test_beat_reaches_dock_panel(self, window_with_docks):
        """END STATE: бит доезжает до панели в доке (проброс не менялся)."""
        beat = Beat(
            pattern_id="p1",
            pattern_name="p1",
            pattern_part=PatternPart(value=Fraction(0)),
            pattern_accent=PatternAccent(value=Fraction(0)),
            source="test-timeline",
        )
        window_with_docks.on_beat(beat)
        beat_widget = window_with_docks.beat_info_widget
        assert beat_widget is not None
        assert beat_widget._pattern_name_display.text.text() == "p1"

    def test_bpm_reaches_dock_panel(self, window_with_docks):
        window_with_docks.on_bpm_updated(128.5)
        bpm_widget = window_with_docks.bpm_info_widget
        assert bpm_widget is not None
        assert bpm_widget.bpm_display.text.text() == "128.5"

    def test_measured_bpm_shown_next_to_base(self, window_with_docks):
        """Phase: измеренный BPM показывается рядом с заданным."""
        window_with_docks.on_bpm_updated(120.0)
        window_with_docks.on_bpm_measured(133.24)
        bpm_widget = window_with_docks.bpm_info_widget
        assert bpm_widget is not None
        assert bpm_widget.bpm_display.text.text() == "120.0 / 133.2"


class TestHostDelivery:
    @pytest.fixture()
    def host_ui(self, qapp):
        """UI-компонент с dock-конфигом (без линка, каналы локальны)."""
        ui = MainUIComponent(
            parent=None,
            config=MainUIComponentConfigSchema().load(  # type: ignore[arg-type]
                {
                    "name": "ui",
                    "type": "ui_main",
                    "main_window": {
                        "docks": {"widgets": [{"type": "bpm_info", "area": "right"}]}
                    },
                }
            ),
        )
        yield ui
        ui.deleteLater()

    def test_widget_registered_in_dock_mode(self, host_ui):
        """Dock-режим до компонента: виджет в окне, проброс состояния живой."""
        window = host_ui.ui_main_window
        assert set(window.docks) == {"bpm_info"}
        assert window.bpm_info_widget is not None
        window.on_bpm_updated(100.0)
        assert window.bpm_info_widget.bpm_display.text.text() == "100.0"


class TestBeatOriginRouting:
    """Поток битов: таймлайн-бит идёт в нижнюю дорожку, аудио — не идёт."""

    @pytest.fixture()
    def window_with_waveform(self, qapp):
        window = _load_window(
            {
                "overlay": {
                    "layout": _OVERLAY["layout"],
                    "widgets": [{"type": "waveform_info", "area": "corner"}],
                }
            }
        )
        yield window
        window.deleteLater()

    @staticmethod
    def _feed_chunk(window) -> None:
        from app.lib.dto.component.audio_stream.waveform_chunk import (
            WaveformChunkData,
        )

        widget = window.waveform_info_widget
        assert widget is not None
        widget.on_waveform_chunk(
            WaveformChunkData(envelope=[0.2] * 16, t_end_ns=1_000_000_000, step_ns=1_000_000)
        )

    @staticmethod
    def _beat(origin=None, t_ns=None) -> Beat:
        kwargs = {} if origin is None else {"origin": origin}
        if t_ns is not None:
            kwargs["t_ns"] = t_ns
        return Beat(
            pattern_id="p1",
            pattern_name="p1",
            pattern_part=PatternPart(value=Fraction(0)),
            pattern_accent=PatternAccent(value=Fraction(3, 4)),
            source="test-timeline",
            **kwargs,
        )

    def test_timeline_beat_feeds_phase_grid(self, window_with_waveform):
        """Метка времени таймлайн-бита становится точкой сетки."""
        window_with_waveform.on_beat(self._beat(t_ns=1_000_000_000))
        widget = window_with_waveform.waveform_info_widget
        assert list(widget._phase._grid) == [1_000_000_000]

    def test_audio_beat_pairs_with_grid(self, window_with_waveform):
        """Распознанный бит даёт Δ от ближайшей точки сетки."""
        from app.lib.dto.component.beats_stream.beat import BeatOrigin

        window_with_waveform.on_beat(self._beat(t_ns=1_000_000_000))
        window_with_waveform.on_beat(self._beat(t_ns=1_500_000_000))
        window_with_waveform.on_beat(self._beat(BeatOrigin.AUDIO, t_ns=1_012_000_000))
        widget = window_with_waveform.waveform_info_widget
        assert widget._phase.value_ms() == pytest.approx(12.0)

    def test_timeline_beat_without_t_ns_does_not_touch_phase(
        self, window_with_waveform
    ):
        """off/tempo: у бита нет метки времени — фаза не считается."""
        window_with_waveform.on_beat(self._beat())
        widget = window_with_waveform.waveform_info_widget
        assert list(widget._phase._grid) == []

    def test_timeline_beat_sets_generated_marker(self, window_with_waveform):
        self._feed_chunk(window_with_waveform)
        window_with_waveform.on_beat(self._beat())
        widget = window_with_waveform.waveform_info_widget
        # off/tempo: планового времени нет — маркер садится на свежую точку
        assert len(widget._grid) == 1
        assert widget._grid[-1][0] == widget._points[-1][1]
        assert widget._grid[-1][1] == pytest.approx(0.75)

    def test_audio_beat_does_not_reach_waveform(self, window_with_waveform):
        """Распознанный бит уже пришёл с волной — дублировать нельзя."""
        from app.lib.dto.component.beats_stream.beat import BeatOrigin

        self._feed_chunk(window_with_waveform)
        window_with_waveform.on_beat(self._beat(BeatOrigin.AUDIO))
        widget = window_with_waveform.waveform_info_widget
        assert not widget._grid
