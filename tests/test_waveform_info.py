"""Тесты WaveformInfo (этап 3): буфер, paint, конфиг-интеграция, канал UI."""

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPoint as _QPoint

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QImage, QPainter

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication

from app.lib.component.ui.main.waveform_info import (
    MARKER_WIDTH,
    OVERLOAD_THRESHOLD,
    WaveformInfo,
)
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData
from app.ui import tokens as design_tokens


@pytest.fixture()
def widget(qapp):
    w = WaveformInfo()
    w.resize(200, 100)
    yield w
    w.deleteLater()


def _chunk(values: list[float], accent: float | None = None) -> WaveformChunkData:
    return WaveformChunkData(envelope=list(values), beat_accent=accent)


def _render(widget) -> QImage:
    """Пиксельный снимок виджета на нейтральном фоне."""
    image = QImage(widget.width(), widget.height(), QImage.Format.Format_ARGB32)
    image.fill(0xFF202020)
    painter = QPainter(image)
    widget.render(painter, _QPoint(0, 0))
    painter.end()
    return image


def _track(widget) -> int:
    return widget._track_height(widget.rect())


def _top_track_has_color(widget, color: QColor) -> bool:
    image = _render(widget)
    track = _track(widget)
    return any(
        image.pixelColor(x, y) == color
        for y in range(track)
        for x in range(widget.width())
    )


def _bottom_track_has_color(widget, color: QColor) -> bool:
    image = _render(widget)
    track = _track(widget)
    return any(
        image.pixelColor(x, y) == color
        for y in range(widget.height() - track, widget.height())
        for x in range(widget.width())
    )


def _marker_height(widget, color: QColor, from_bottom: bool) -> int | None:
    """Высота колонки в пикселях: расстояние от края до дальнего торца."""
    image = _render(widget)
    track = _track(widget)
    height = widget.height()
    rows = [
        y
        for y in (range(height - track, height) if from_bottom else range(track))
        if any(image.pixelColor(x, y) == color for x in range(widget.width()))
    ]
    if not rows:
        return None
    return height - min(rows) if from_bottom else max(rows) + 1


def test_buffer_grows_and_evicts(widget):
    widget.on_waveform_chunk(_chunk([0.5] * 64))
    widget.on_waveform_chunk(_chunk([0.2] * 64))
    assert len(widget._points) == 128
    # прогнать сильно больше ёмкости — старые вытесняются
    for _ in range(40):
        widget.on_waveform_chunk(_chunk([0.9] * 64))
    assert len(widget._points) <= widget._palette_capacity
    assert widget._points[-1][0] == pytest.approx(0.9)


def test_paint_empty_and_filled(widget):
    # пустой буфер — paint не падает
    _render(widget)
    widget.on_waveform_chunk(_chunk([0.5] * 64))
    _render(widget)  # заполненный — тоже


def test_overload_color(widget):
    widget.on_waveform_chunk(_chunk([0.1] * 64))
    image_normal = _render(widget)
    widget2 = WaveformInfo()
    widget2.resize(200, 100)
    try:
        widget2.on_waveform_chunk(_chunk([1.0] * 64))
        image_overload = _render(widget2)
        assert image_overload != image_normal
    finally:
        widget2.deleteLater()
    assert OVERLOAD_THRESHOLD == 0.95


def test_detected_marker_lands_on_last_point_and_evicts(widget):
    """Маркер распознанного бита — в последней точке чанка, вытесняется с ней."""
    widget.on_waveform_chunk(_chunk([0.2] * 64, accent=0.8))
    assert widget._points[-1][1] == pytest.approx(0.8)
    assert sum(1 for _, detected, _ in widget._points if detected is not None) == 1
    for _ in range(12):
        widget.on_waveform_chunk(_chunk([0.1] * 64))
    assert len(widget._points) <= widget._palette_capacity
    assert all(detected is None for _, detected, _ in widget._points)


def test_top_track_pixels_follow_marker(widget):
    """Верхняя дорожка: цвет warning_base есть при маркере и нет без него."""
    warning = QColor(design_tokens.color("warning_base"))
    widget.on_waveform_chunk(_chunk([0.1] * 64))
    assert not _top_track_has_color(widget, warning)
    widget.on_waveform_chunk(_chunk([0.1] * 64, accent=1.0))
    assert _top_track_has_color(widget, warning)


def test_marker_count_grows_with_accented_chunks(widget):
    """Каждый чанк с битом добавляет ровно один маркер."""
    for expected in range(1, 4):
        widget.on_waveform_chunk(_chunk([0.2] * 8, accent=0.5))
        assert (
            sum(1 for _, detected, _ in widget._points if detected is not None)
            == expected
        )


def test_generated_marker_lands_on_last_point_and_evicts(widget):
    """Маркер таймлайна — в последней точке буфера, вытесняется с ней."""
    widget.on_waveform_chunk(_chunk([0.2] * 64))
    widget.on_generated_beat(0.75)
    assert widget._points[-1][2] == pytest.approx(0.75)
    assert sum(1 for _, _, generated in widget._points if generated is not None) == 1
    for _ in range(12):
        widget.on_waveform_chunk(_chunk([0.1] * 64))
    assert all(generated is None for _, _, generated in widget._points)


def test_generated_marker_pending_until_first_chunk(widget):
    """Бит до первого чанка не теряется: ждёт и садится на свежую точку."""
    widget.on_generated_beat(0.6)
    assert widget._pending_generated == pytest.approx(0.6)
    assert not widget._points
    widget.on_waveform_chunk(_chunk([0.2] * 16))
    assert widget._pending_generated is None
    assert widget._points[-1][2] == pytest.approx(0.6)
    assert sum(1 for _, _, generated in widget._points if generated is not None) == 1


def test_generated_marker_clamps_accent(widget):
    """Сырой акцент снаружи 0..1 зажимается, как и у распознанного бита."""
    widget.on_waveform_chunk(_chunk([0.2] * 8))
    widget.on_generated_beat(3.5)
    assert widget._points[-1][2] == pytest.approx(1.0)


def test_bottom_track_pixels_follow_generated_marker(widget):
    """Нижняя дорожка: accent_hover есть при маркере и нет без него."""
    accent_hover = QColor(design_tokens.color("accent_hover"))
    widget.on_waveform_chunk(_chunk([0.1] * 64))
    assert not _bottom_track_has_color(widget, accent_hover)
    widget.on_generated_beat(1.0)
    assert _bottom_track_has_color(widget, accent_hover)


def test_tracks_do_not_share_colors(widget):
    """Дорожки различимы: верхняя рисует warning_base, нижняя accent_hover."""
    warning = QColor(design_tokens.color("warning_base"))
    accent_hover = QColor(design_tokens.color("accent_hover"))
    assert warning != accent_hover
    widget.on_waveform_chunk(_chunk([0.1] * 64, accent=1.0))
    widget.on_generated_beat(1.0)
    assert _top_track_has_color(widget, warning)
    assert _bottom_track_has_color(widget, accent_hover)
    assert not _bottom_track_has_color(widget, warning)


def test_wave_reaches_widget_edges(qapp):
    """Границы виджета — максимум амплитуды: пик 1.0 виден в полосе меток."""
    widget = WaveformInfo()
    widget.resize(200, 100)
    try:
        widget.on_waveform_chunk(_chunk([1.0]))
        image = _render(widget)
        # волна рисуется в нулевом столбце; полоса затемняет её, но столбец
        # с сигналом обязан отличаться от пустого столбца той же строки
        assert image.pixelColor(0, 2) != image.pixelColor(
            5, 2
        ), "пик амплитуды 1.0 не доходит до верхней грани"
        assert image.pixelColor(0, 97) != image.pixelColor(
            5, 97
        ), "пик амплитуды 1.0 не доходит до нижней грани"
    finally:
        widget.deleteLater()


def test_marker_height_follows_accent(qapp):
    """Высота колонки — акцент: слабый бит заметно ниже сильного."""
    accent_hover = QColor(design_tokens.color("accent_hover"))
    heights = {}
    for accent in (0.2, 1.0):
        widget = WaveformInfo()
        widget.resize(200, 100)
        try:
            widget.on_waveform_chunk(_chunk([0.1] * 8))
            widget.on_generated_beat(accent)
            heights[accent] = _marker_height(widget, accent_hover, from_bottom=True)
        finally:
            widget.deleteLater()
    short, tall = heights[0.2], heights[1.0]
    assert short is not None and tall is not None
    assert tall > short * 2


def test_marker_column_width_and_cap(qapp):
    """Колонка 3 px, торец 5 px: ширина не зависит от акцента."""
    widget = WaveformInfo()
    widget.resize(240, 100)
    try:
        widget.on_waveform_chunk(_chunk([0.1] * 8))
        widget.on_generated_beat(1.0)
        widget.on_waveform_chunk(_chunk([0.1] * 30))
        accent_hover = QColor(design_tokens.color("accent_hover"))
        image = _render(widget)
        track = _track(widget)
        height = widget.height()
        runs = []
        for y in range(height - track, height):
            runs.extend(_row_runs_for(image, widget, y, accent_hover))
        assert MARKER_WIDTH in runs, "нет колонки шириной 3 px"
        assert 5 in runs, "нет торца шириной 5 px"
    finally:
        widget.deleteLater()


def _row_runs_for(image: QImage, widget, y: int, color: QColor) -> list[int]:
    runs: list[int] = []
    current = 0
    for x in range(widget.width()):
        if image.pixelColor(x, y) == color:
            current += 1
        elif current:
            runs.append(current)
            current = 0
    if current:
        runs.append(current)
    return runs


def test_grid_column_visible_over_wave(qapp):
    """Сетка рисуется поверх волны: столбец точки таймлайна отличается от
    соседнего столбца даже при почти нулевой амплитуде."""
    widget = WaveformInfo()
    widget.resize(200, 100)
    try:
        widget.on_waveform_chunk(_chunk([0.05] * 8))
        widget.on_generated_beat(0.0)
        widget.on_waveform_chunk(_chunk([0.05] * 30))
        image = _render(widget)
        n = len(widget._points)
        step = (widget.width() - 1) / max(1, n - 1)
        x = int(7 * step)
        y = 8
        assert image.pixelColor(x, y) != image.pixelColor(
            x + 3, y
        ), "столбец сетки не отличается от соседнего — сетка не рисуется поверх"
    finally:
        widget.deleteLater()


def _chip_region_diff(before: QImage, after: QImage, widget) -> bool:
    """Отличается ли правый верхний угол (область чипа Δ)."""
    return any(
        before.pixelColor(x, y) != after.pixelColor(x, y)
        for x in range(max(0, widget.width() - 120), widget.width())
        for y in range(0, 24)
    )


def test_delta_chip_appears_with_pairs(qapp):
    """Пара «бит ↔ сетка» рисует чип Δ в правом верхнем углу."""
    widget = WaveformInfo()
    widget.resize(300, 100)
    try:
        widget.on_waveform_chunk(_chunk([0.1] * 4))
        before = _render(widget)
        widget.on_grid_beat(1_000_000_000)
        widget.on_grid_beat(1_500_000_000)
        widget.on_detected_beat(1_015_000_000)
        after = _render(widget)
        assert widget._phase.value_ms() == pytest.approx(15.0)
        assert _chip_region_diff(before, after, widget), "чип Δ не нарисован"
    finally:
        widget.deleteLater()


@pytest.mark.parametrize(
    ("offset_ms", "color_name"),
    [(-5, "success_base"), (15, "warning_base"), (25, "danger_base")],
)
def test_delta_chip_color_thresholds(qapp, offset_ms, color_name):
    """Цвет чипа: ≤10 мс норма, ≤20 warning, выше — danger."""
    widget = WaveformInfo()
    widget.resize(300, 100)
    try:
        widget.on_grid_beat(1_000_000_000)
        widget.on_grid_beat(1_500_000_000)
        widget.on_detected_beat(1_000_000_000 + offset_ms * 1_000_000)
        assert widget._delta_color_name() == color_name
    finally:
        widget.deleteLater()


def test_delta_chip_absent_without_pairs(qapp):
    """Без пар чип не рисуется; одиночная точка сетки значения не даёт."""
    widget = WaveformInfo()
    widget.resize(300, 100)
    try:
        widget.on_waveform_chunk(_chunk([0.1] * 4))
        before = _render(widget)
        widget.on_grid_beat(1_000_000_000)
        after = _render(widget)
        assert widget._delta_color_name() is None
        assert not _chip_region_diff(before, after, widget)
    finally:
        widget.deleteLater()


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
    END STATE: виджет получил точки волны и маркеры распознанных битов."""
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
        while time.monotonic() < deadline and len(widget._points) == 0:
            QCoreApplication.processEvents()
            time.sleep(0.01)
        assert (
            len(widget._points) > 0
        ), "осциллограмма пуста — огибающая не дошла до виджета"
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not any(
            detected is not None for _, detected, _ in widget._points
        ):
            QCoreApplication.processEvents()
            time.sleep(0.01)
        markers = [
            index
            for index, (_, detected, _) in enumerate(widget._points)
            if detected is not None
        ]
        assert markers, "маркеры распознанных битов не появились за 3 с"
        # aubio.tempo на synth-клик-треке выдаёт биты разреженно (часть
        # кликов пропускает), поэтому точное число маркеров не фиксируем:
        # проверяем, что они дошли и живут внутри буфера
        assert all(0 <= index < len(widget._points) for index in markers)
        # UI подключён только к аудио-потоку: генерируемых маркеров нет,
        # иначе распознанные биты дублировались бы на нижней дорожке
        assert all(
            generated is None for _, _, generated in widget._points
        ), "генерируемые маркеры появились без таймлайна"
        assert len(widget._points) <= widget._palette_capacity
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
        while time.monotonic() < deadline and len(widget._points) == 0:
            QCoreApplication.processEvents()
            time.sleep(0.01)
        assert audio._thread is not None, "toggle_pause не запустил захват аудио"
        assert (
            len(widget._points) > 0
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


def test_generated_markers_keep_buffer_order(widget):
    """Без вытеснения индексы генерируемых маркеров растут по буферу."""
    widget.on_waveform_chunk(_chunk([0.2] * 8))
    widget.on_generated_beat(0.5)
    widget.on_waveform_chunk(_chunk([0.2] * 8))
    widget.on_generated_beat(1.0)
    indices = [
        index
        for index, (_, _, generated) in enumerate(widget._points)
        if generated is not None
    ]
    assert indices == [7, 15]
