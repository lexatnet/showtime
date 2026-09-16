"""Тесты WaveformInfo (этап 3): буфер, paint, конфиг-интеграция, канал UI."""

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPoint as _QPoint

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QImage, QPainter

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication

from app.lib.component.ui.main.waveform_info import (
    OVERLOAD_THRESHOLD,
    WaveformInfo,
)
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema


@pytest.fixture()
def widget(qapp):
    w = WaveformInfo()
    w.resize(200, 100)
    yield w
    w.deleteLater()


def _render(widget) -> QImage:
    """Пиксельный снимок: QGraphicsOpacityEffect гасит render в QImage —
    эффект временно снимается (в реальном окне отрисовка идёт через виджет)."""
    widget.setGraphicsEffect(None)
    image = QImage(widget.width(), widget.height(), QImage.Format.Format_ARGB32)
    image.fill(0xFF202020)
    painter = QPainter(image)
    widget.render(painter, _QPoint(0, 0))
    painter.end()
    from PySide6.QtWidgets import QGraphicsOpacityEffect

    opacity_effect = QGraphicsOpacityEffect(widget)
    opacity_effect.setOpacity(0.5)
    widget.setGraphicsEffect(opacity_effect)
    return image


def test_buffer_grows_and_evicts(widget):
    widget.on_waveform_chunk([0.5] * 64)
    widget.on_waveform_chunk([0.2] * 64)
    assert len(widget._envelope) == 128
    # прогнать сильно больше ёмкости — старые вытесняются
    for _ in range(40):
        widget.on_waveform_chunk([0.9] * 64)
    assert len(widget._envelope) <= widget._palette_capacity
    assert list(widget._envelope)[-1] == pytest.approx(0.9)


def test_paint_empty_and_filled(widget):
    # пустой буфер — paint не падает
    _render(widget)
    widget.on_waveform_chunk([0.5] * 64)
    _render(widget)  # заполненный — тоже


def test_overload_color(widget):
    widget.on_waveform_chunk([0.1] * 64)
    image_normal = _render(widget)
    widget2 = WaveformInfo()
    widget2.resize(200, 100)
    try:
        widget2.on_waveform_chunk([1.0] * 64)
        image_overload = _render(widget2)
        assert image_overload != image_normal
    finally:
        widget2.deleteLater()
    assert OVERLOAD_THRESHOLD == 0.95


def test_beat_flash_marker(widget):
    widget.on_beat_flash(0.9)
    _render(widget)  # не падает, маркер отрисован
    assert widget._last_accent == pytest.approx(0.9)


_LAYOUT = {
    "type": "grid",
    "rows": [{"row": 0, "stretch_factor": 1}],
    "columns": [{"column": 0, "stretch_factor": 1}],
    "areas": [{"name": "a", "row": 0, "column": 0}],
}


def _ui_payload(widget_type: str) -> dict:
    return {
        "type": "ui_main",
        "name": "ui1",
        "main_window": {
            "overlay": {
                "layout": _LAYOUT,
                "widgets": [{"type": widget_type, "area": "a"}],
            }
        },
    }


def test_widget_type_in_schema():
    """WAVEFORM_INFO принимается схемой overlay.widgets; мусор отклоняется."""
    from marshmallow import ValidationError

    schema = MainUIComponentConfigSchema()
    loaded = schema.load(_ui_payload("waveform_info"))
    types = [w.type for w in loaded.main_window.overlay.widgets]
    assert "waveform_info" in types
    with pytest.raises(ValidationError):
        schema.load(_ui_payload("nonexistent_widget"))


def test_ui_component_accepts_audio_control_channel(qapp):
    """UI-сторона: MainUIComponent подключает AudioControlChannel как SOURCE."""
    from app.lib.channel.audio_stream_control import AudioControlChannel
    from app.lib.channel.connection_role import ConnectionRole
    from app.lib.component.ui.main.component import MainUIComponent
    from app.lib.dto.component.component_type import ComponentType
    from app.lib.dto.component.ui.main.config import MainUIComponentConfig

    config = MainUIComponentConfig(type=ComponentType.UI_MAIN, name="ui1")
    component = MainUIComponent(parent=None, config=config)
    link_channel = AudioControlChannel(parent=None, objectName="link/audio-control")
    try:
        component.connect_channel(ConnectionRole.SOURCE, link_channel)
        assert component.audio_control_channel is not None
        # TARGET-роль для UI запрещена
        from app.lib.channel.base import ExceptionConnectSourceAsTarget

        with pytest.raises(ExceptionConnectSourceAsTarget):
            component.connect_channel(ConnectionRole.TARGET, link_channel)
    finally:
        link_channel.deleteLater()
        component.deleteLater()


def test_waveform_reaches_widget_through_host(tmp_path, qapp):
    """Сквозной путь: Host с audio_stream + ui_main c waveform_info →
    END STATE: виджет получил чанки, включение пришло по каналу от UI."""
    import json
    import time

    from PySide6.QtCore import QCoreApplication

    from app.lib.config.config import Config
    from app.lib.host import Host
    from tests.support.config_builder import make_args, write_config

    cfg = {
        "components": [
            {
                "type": "ui_main",
                "name": "main-ui",
                "main_window": {
                    "overlay": {
                        "layout": _LAYOUT,
                        "widgets": [{"type": "waveform_info", "area": "a"}],
                    }
                },
            },
            {
                "type": "audio_stream",
                "name": "main-audio",
                "source": "synth",
                "synth_bpm": 240.0,
            },
        ],
        "connections": [
            {
                "protocols": ["audio_control"],
                "sources": ["main-ui"],
                "targets": ["main-audio"],
            }
        ],
    }
    cfg_path = write_config(tmp_path, cfg["components"], cfg["connections"])
    host = Host(config=Config(make_args(cfg_path)), app=qapp)
    host.run()
    audio = host.components.get_by_name("main-audio")
    # тест без beats/slides-компонентов: on_signal_host_connected упал на
    # get_state (каналы не слинкованы) — вызываю включение огибающей напрямую,
    # как это делает hook после готовности каналов в полной конфигурации
    ui_comp = host.components.get_by_name("main-ui")
    ui_comp.beats_stream_control_channel.mark_linking_complete()
    ui_comp.slides_stream_control_channel.mark_linking_complete()
    audio.beats_stream_channel.mark_linking_complete()
    audio.beats_stream_control_channel.mark_linking_complete()
    widget = ui_comp.ui_main_window.waveform_info_widget
    assert widget is not None
    ui_comp._request_audio_waveform_if_needed()
    audio.start()
    try:
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and len(widget._envelope) == 0:
            QCoreApplication.processEvents()
            time.sleep(0.01)
        assert (
            len(widget._envelope) > 0
        ), "осциллограмма пуста — огибающая не дошла до виджета"
    finally:
        audio.stop()


def test_toggle_pause_starts_audio_capture(tmp_path, qapp):
    """Пауза (Space) управляет захватом: toggle_pause → START аудио-компоненту.

    END STATE: после ui_comp.on_toggle_pause() воркер запущен и огибающая
    доходит до виджета осциллограммы (раньше UI никогда не слал START —
    осциллограмма оставалась пустой).
    """
    import time

    from PySide6.QtCore import QCoreApplication

    from app.lib.component.ui.main.status import Status as MainUIStatus
    from app.lib.config.config import Config
    from app.lib.host import Host
    from tests.support.config_builder import make_args, write_config

    cfg = {
        "components": [
            {
                "type": "ui_main",
                "name": "main-ui",
                "main_window": {
                    "overlay": {
                        "layout": _LAYOUT,
                        "widgets": [{"type": "waveform_info", "area": "a"}],
                    }
                },
            },
            {
                "type": "audio_stream",
                "name": "main-audio",
                "source": "synth",
                "synth_bpm": 240.0,
            },
        ],
        "connections": [
            {
                "protocols": ["audio_control"],
                "sources": ["main-ui"],
                "targets": ["main-audio"],
            }
        ],
    }
    cfg_path = write_config(tmp_path, cfg["components"], cfg["connections"])
    host = Host(config=Config(make_args(cfg_path)), app=qapp)
    host.run()
    audio = host.components.get_by_name("main-audio")
    ui_comp = host.components.get_by_name("main-ui")
    # минимальный конфиг без beats/slides: отметить их каналы готовыми,
    # как это делает хост в полной конфигурации
    ui_comp.beats_stream_control_channel.mark_linking_complete()
    ui_comp.slides_stream_control_channel.mark_linking_complete()
    audio.beats_stream_channel.mark_linking_complete()
    audio.beats_stream_control_channel.mark_linking_complete()
    ui_comp._request_audio_waveform_if_needed()
    widget = ui_comp.ui_main_window.waveform_info_widget
    assert widget is not None
    try:
        # IDLE → toggle_pause шлёт START и таймлайну, и аудио-компоненту
        assert audio._thread is None
        ui_comp.on_toggle_pause()
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and len(widget._envelope) == 0:
            QCoreApplication.processEvents()
            time.sleep(0.01)
        assert audio._thread is not None, "toggle_pause не запустил захват аудио"
        assert (
            len(widget._envelope) > 0
        ), "осциллограмма пуста — огибающая не дошла до виджета"
        # обратный путь: STOP останавливает worker-поток. В реальном
        # приложении статус UI обновляет таймлайн (signal_status_updated);
        # в минимальном конфиге таймлайна нет — эмулируем его ответ.
        ui_comp.ui_main_window.status = MainUIStatus.IN_PROGRESS
        ui_comp.on_toggle_pause()
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline and audio._thread is not None:
            QCoreApplication.processEvents()
            time.sleep(0.01)
        assert audio._thread is None, "toggle_pause не остановил захват аудио"
    finally:
        audio.stop()
