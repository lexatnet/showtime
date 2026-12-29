"""Тесты WaveformInfo: буфер, paint, конфиг-интеграция, канал UI."""

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPoint as _QPoint

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QImage, QPainter

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication

from app.lib.component.ui.main.waveform_info import (
    MARKER_WIDTH,
    OVERLOAD_RELEASE,
    OVERLOAD_THRESHOLD,
    WaveformInfo,
    overload_mask,
)
from app.lib.config.component.ui.main.schema import MainUIComponentConfigSchema
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData
from app.lib.dto.component.beats_stream.phase_feedback import (
    PhaseFeedbackData,
    PhaseVerdict,
)
from app.ui import tokens as design_tokens


@pytest.fixture()
def widget(qapp):
    w = WaveformInfo()
    w.resize(200, 100)
    yield w
    w.deleteLater()


_CHUNK_STEP_NS = 1_000_000  # шаг точки огибающей в тестах — 1 мс
_TEST_CLOCK_NS = [1_000_000_000]


def _chunk(
    values: list[float],
    accent: float | None = None,
    beat_shift_ns: int = 0,
    t_end_ns: int | None = None,
) -> WaveformChunkData:
    """Чанк огибающей с осью времени: шаг 1 мс, время растёт от вызова.

    ``beat_shift_ns`` сдвигает время бита относительно конца чанка (обычно
    бит датирован раньше — онсет попал внутрь чанка).
    """
    if t_end_ns is None:
        t_end_ns = _TEST_CLOCK_NS[0] + len(values) * _CHUNK_STEP_NS
        _TEST_CLOCK_NS[0] = t_end_ns
    else:
        _TEST_CLOCK_NS[0] = t_end_ns
    beat_t_ns = None if accent is None else t_end_ns + beat_shift_ns
    return WaveformChunkData(
        envelope=list(values),
        t_end_ns=t_end_ns,
        step_ns=_CHUNK_STEP_NS,
        beat_accent=accent,
        beat_t_ns=beat_t_ns,
    )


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


# красный доминирует над синим у danger_base (#E5534B), у accent_base
# (#4C8DFF) — наоборот; антиалиасинг с тёмным фоном знак разницы не меняет,
# поэтому точное равенство токену здесь не нужно (линия 1.2 px и AA)
_RED_DOMINANCE = 40


def _danger_columns(widget) -> list[int]:
    """Колонки в теле волны, где линия нарисована danger_base."""
    image = _render(widget)
    track = _track(widget)
    return [
        x
        for x in range(widget.width())
        if any(
            image.pixelColor(x, y).red() - image.pixelColor(x, y).blue()
            > _RED_DOMINANCE
            for y in range(track, widget.height() - track)
        )
    ]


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


def test_overload_mask_hysteresis():
    """Маска: вход 0.95, спад держится до 0.90, ниже — выход."""
    assert overload_mask([]) == []
    assert overload_mask([0.1, 0.5, 0.94]) == [False, False, False]
    # одиночный пик — только он
    assert overload_mask([0.1, 1.0, 0.1]) == [False, True, False]
    # вход строго по порогу включительно
    assert overload_mask([0.95, 0.2]) == [True, False]
    # 0.92 без открытого участка не открывает его
    assert overload_mask([0.92, 0.1]) == [False, False]
    # открытый участок держится на 0.92, закрывается на 0.90
    assert overload_mask([0.99, 0.92, 0.88, 0.90, 0.1]) == [
        True,
        True,
        False,
        False,
        False,
    ]


def test_overload_color(widget):
    """Волна целиком в перегрузе — красная по всей ширине (бывшее поведение)."""
    widget.on_waveform_chunk(_chunk([1.0] * 64))
    danger = _danger_columns(widget)
    # хорды идут через ~3 px (64 точки на 200 px) — краснота от края до края
    assert danger
    assert min(danger) <= 2
    assert max(danger) >= widget.width() - 4
    assert OVERLOAD_THRESHOLD == 0.95
    assert OVERLOAD_RELEASE < OVERLOAD_THRESHOLD


def test_wave_below_threshold_has_no_danger(widget):
    """Тихий буфер красного не даёт вовсе (раньше красился по max)."""
    widget.on_waveform_chunk(_chunk([0.5] * 64))
    assert _danger_columns(widget) == []


def test_overload_paints_only_exceeded_segment(widget):
    """Смешанный буфер: красный только x-диапазон превысивших точек."""
    widget.resize(240, 100)
    quiet = [0.1] * 60
    loud = [1.0] * 12
    widget.on_waveform_chunk(_chunk(quiet + loud + quiet))
    danger = _danger_columns(widget)
    assert danger
    n = len(widget._points)
    rect = widget.rect()
    # участок + одна колонка по краям (соединительные линии красятся по соседу)
    first = widget._x_for_position(rect, 60.0, n)
    last = widget._x_for_position(rect, 71.0, n)
    assert min(danger) >= first - 2
    assert max(danger) <= last + 3


def test_wave_strokes_same_width_integer_columns(qapp):
    """Штрихи одной ширины, число колонок — по решётке времени."""
    widget = WaveformInfo()
    widget.resize(800, 100)
    accent = QColor(design_tokens.color("accent_base"))
    try:
        widget.on_waveform_chunk(_chunk([0.5] * 60))
        image = _render(widget)
        row = widget.height() // 2
        runs = _row_runs_for(image, widget, row, accent)
        assert set(runs) == {1}, f"ширина штриха гуляет: {sorted(set(runs))}"
        _pitch, columns = widget._lattice(widget.rect(), len(widget._points))
        assert len(runs) == columns, "колонок должно быть ровно по решётке"
    finally:
        widget.deleteLater()


def test_wave_gaps_are_uniform(qapp):
    """Промежутки между штрихами — по целому шагу, без «каждого десятого»."""
    for width in (400, 567, 800, 1200):
        widget = WaveformInfo()
        widget.resize(width, 100)
        try:
            widget.on_waveform_chunk(_chunk([0.5] * 516))
            image = _render(widget)
            row = widget.height() // 2
            lit = _lit_columns(image, widget, row)
            pitch, columns = widget._lattice(widget.rect(), 516)
            extra = widget.width() - 1 - (columns - 1) * pitch
            steps = [right - left for left, right in zip(lit, lit[1:])]
            assert len(lit) == columns, f"W={width}: колонок {len(lit)} != {columns}"
            # первый промежуток шире на остаток деления, остальные — ровно шаг
            assert steps[0] in {pitch, pitch + extra}, f"W={width}: {steps[:3]}"
            assert set(steps[1:]) == {pitch}, f"W={width}: промежутки {set(steps[1:])}"
        finally:
            widget.deleteLater()


def test_wave_collapses_points_into_column_peak(qapp):
    """Точки, севшие в одну колонку узкого виджета, свёрнуты в max."""
    widget = WaveformInfo()
    widget.resize(100, 100)
    accent = QColor(design_tokens.color("accent_base"))
    try:
        values = [0.2] * 200
        values[150] = 0.9
        widget.on_waveform_chunk(_chunk(values))
        image = _render(widget)
        n = len(widget._points)
        # пик из бина колонки: верх 5.9 засвечивает строку 25, тихие 0.2 — нет
        x = widget._x_for_position(widget.rect(), 150.0, n)
        assert image.pixelColor(x, 25) == accent
        assert image.pixelColor(x + 1, 25) != accent
        # ни одна колонка не пропала и не нарисована дважды
        lit = _lit_columns(image, widget, widget.height() // 2)
        pitch, columns = widget._lattice(widget.rect(), n)
        assert len(lit) == columns
        assert {right - left for left, right in zip(lit, lit[1:])} == {pitch}
    finally:
        widget.deleteLater()


def test_detected_event_lands_on_beat_time_and_evicts(widget):
    """Распознанный бит — событие со временем онсета, а не с концом чанка."""
    chunk = _chunk([0.2] * 64, accent=0.8, beat_shift_ns=-5_000_000)
    widget.on_waveform_chunk(chunk)
    assert len(widget._detected) == 1
    t_ns, accent = widget._detected[0]
    assert accent == pytest.approx(0.8)
    assert t_ns == chunk.beat_t_ns
    assert t_ns == chunk.t_end_ns - 5_000_000
    for _ in range(110):  # 7 с истории при окне 6 с — событие вытесняется
        widget.on_waveform_chunk(_chunk([0.1] * 64))
    assert not widget._detected
    assert len(widget._points) <= widget._palette_capacity


def test_top_track_pixels_follow_marker(widget):
    """Верхняя дорожка: цвет warning_base есть при маркере и нет без него."""
    warning = QColor(design_tokens.color("warning_base"))
    widget.on_waveform_chunk(_chunk([0.1] * 64))
    assert not _top_track_has_color(widget, warning)
    widget.on_waveform_chunk(_chunk([0.1] * 64, accent=1.0))
    assert _top_track_has_color(widget, warning)


def test_marker_count_grows_with_accented_chunks(widget):
    """Каждый чанк с битом добавляет ровно одно событие."""
    for expected in range(1, 4):
        widget.on_waveform_chunk(_chunk([0.2] * 8, accent=0.5))
        assert len(widget._detected) == expected


def test_generated_marker_lands_on_planned_time_and_evicts(widget):
    """Маркер таймлайна — событие на плановое время, уходит вместе с буфером."""
    widget.on_waveform_chunk(_chunk([0.2] * 64))
    t_ns = widget._points[-1][1] - 10_000_000
    widget.on_generated_beat(0.75, t_ns)
    assert len(widget._grid) == 1
    assert widget._grid[0][0] == t_ns
    assert widget._grid[0][1] == pytest.approx(0.75)
    for _ in range(110):  # 7 с истории при окне 6 с — событие вытесняется
        widget.on_waveform_chunk(_chunk([0.1] * 64))
    assert not widget._grid


def test_generated_marker_pending_until_first_chunk(widget):
    """Бит до первого чанка не теряется: ждёт и садится на свежую точку."""
    widget.on_generated_beat(0.6)
    assert list(widget._unanchored_grid) == [pytest.approx(0.6)]
    assert not widget._points
    widget.on_waveform_chunk(_chunk([0.2] * 16))
    assert not widget._unanchored_grid
    assert len(widget._grid) == 1
    assert widget._grid[0][0] == widget._points[-1][1]
    assert widget._grid[0][1] == pytest.approx(0.6)


def test_generated_marker_clamps_accent(widget):
    """Сырой акцент снаружи 0..1 зажимается, как и у распознанного бита."""
    widget.on_waveform_chunk(_chunk([0.2] * 8))
    widget.on_generated_beat(3.5, widget._points[-1][1])
    assert widget._grid[-1][1] == pytest.approx(1.0)


def test_bottom_track_pixels_follow_generated_marker(widget):
    """Нижняя дорожка: accent_hover есть при маркере и нет без него."""
    accent_hover = QColor(design_tokens.color("accent_hover"))
    widget.on_waveform_chunk(_chunk([0.1] * 64))
    assert not _bottom_track_has_color(widget, accent_hover)
    widget.on_generated_beat(1.0, widget._points[-1][1])
    assert _bottom_track_has_color(widget, accent_hover)


def test_tracks_do_not_share_colors(widget):
    """Дорожки различимы: верхняя рисует warning_base, нижняя accent_hover."""
    warning = QColor(design_tokens.color("warning_base"))
    accent_hover = QColor(design_tokens.color("accent_hover"))
    assert warning != accent_hover
    widget.on_waveform_chunk(_chunk([0.1] * 64, accent=1.0))
    widget.on_generated_beat(1.0, widget._points[-1][1])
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
            widget.on_generated_beat(accent, widget._points[-1][1])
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
        widget.on_generated_beat(1.0, widget._points[-1][1])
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


def _lit_columns(
    image: QImage, widget, y: int, color: QColor | None = None
) -> list[int]:
    """Столбцы, засвеченные волной в строке ``y``."""
    target = color if color is not None else QColor(design_tokens.color("accent_base"))
    return [x for x in range(widget.width()) if image.pixelColor(x, y) == target]


def test_grid_column_visible_over_wave(qapp):
    """Сетка рисуется поверх волны: столбец точки таймлайна отличается от
    соседнего столбца даже при почти нулевой амплитуде."""
    widget = WaveformInfo()
    widget.resize(200, 100)
    try:
        chunk = _chunk([0.05] * 8)
        widget.on_waveform_chunk(chunk)
        # 7-я точка чанка: событие с этим временем должно лечь ровно в неё
        widget.on_generated_beat(0.0, chunk.t_end_ns)
        widget.on_waveform_chunk(_chunk([0.05] * 30))
        image = _render(widget)
        n = len(widget._points)
        x = widget._x_for_position(widget.rect(), 7.0, n)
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
    component = MainUIComponent(parent=None, component_config=config)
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


def test_waveform_reaches_widget_through_host(tmp_path, qapp, paced_synth):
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
        while time.monotonic() < deadline and not widget._detected:
            QCoreApplication.processEvents()
            time.sleep(0.01)
        # aubio.tempo на synth-клик-треке выдаёт биты разреженно (часть
        # кликов пропускает), поэтому точное число событий не фиксируем:
        # проверяем, что они дошли, несут время и живут внутри буфера
        assert widget._detected, "события распознанных битов не появились за 3 с"
        times = [t_ns for _, t_ns in widget._points]
        assert all(times[0] <= t_ns <= times[-1] for t_ns, _ in widget._detected)
        # UI подключён только к аудио-потоку: генерируемых событий нет,
        # иначе распознанные биты дублировались бы на нижней дорожке
        assert not widget._grid, "генерируемые маркеры появились без таймлайна"
        assert len(widget._points) <= widget._palette_capacity
    finally:
        audio.stop()


def test_toggle_pause_starts_audio_capture(tmp_path, qapp, paced_synth):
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


def test_generated_markers_keep_time_order(widget):
    """События сетки хранятся в порядке времени."""
    first = _chunk([0.2] * 8)
    widget.on_waveform_chunk(first)
    widget.on_generated_beat(0.5, first.t_end_ns - 4 * _CHUNK_STEP_NS)
    second = _chunk([0.2] * 8)
    widget.on_waveform_chunk(second)
    widget.on_generated_beat(1.0, second.t_end_ns)
    times = [t_ns for t_ns, _ in widget._grid]
    assert times == sorted(times)
    assert len(times) == 2


def _bottom_marker_center(widget, color: QColor) -> float | None:
    """Центр колонки на нижней дорожке (None — колонки нет)."""
    image = _render(widget)
    track = _track(widget)
    height = widget.height()
    columns = [
        x
        for x in range(widget.width())
        if any(image.pixelColor(x, y) == color for y in range(height - track, height))
    ]
    if not columns:
        return None
    return (columns[0] + columns[-1]) / 2.0


def test_marker_position_follows_time_not_arrival(qapp):
    """Маркер стоит по своему времени: середина буфера — середина виджета."""
    widget = WaveformInfo()
    widget.resize(200, 100)
    accent_hover = QColor(design_tokens.color("accent_hover"))
    try:
        chunk = _chunk([0.1] * 100)
        widget.on_waveform_chunk(chunk)
        times = [t_ns for _, t_ns in widget._points]
        # середина по времени, а не «последняя точка» (раньше маркер был бы
        # у правого края)
        middle_ns = (times[0] + times[-1]) // 2
        widget.on_generated_beat(1.0, middle_ns)
        center = _bottom_marker_center(widget, accent_hover)
        assert center is not None
        expected = widget.width() / 2.0
        assert abs(center - expected) <= 2.0, f"маркер в {center}, ждали {expected}"
    finally:
        widget.deleteLater()


def test_future_event_not_drawn_until_covered(qapp):
    """Бит с временем за правым краем не рисуется, пока чанк его не покрыл."""
    widget = WaveformInfo()
    widget.resize(200, 100)
    accent_hover = QColor(design_tokens.color("accent_hover"))
    try:
        chunk = _chunk([0.1] * 32)
        widget.on_waveform_chunk(chunk)
        future_ns = chunk.t_end_ns + 30_000_000  # на 30 мс позже буфера
        widget.on_generated_beat(1.0, future_ns)
        assert _bottom_marker_center(widget, accent_hover) is None
        # чанк накрыл это время — маркер появился
        widget.on_waveform_chunk(_chunk([0.1] * 40, t_end_ns=future_ns + 10_000_000))
        assert _bottom_marker_center(widget, accent_hover) is not None
    finally:
        widget.deleteLater()


def test_position_for_time_interpolates_and_bounds(qapp):
    """Позиция по времени: интерполяция между точками, за буфером — None."""
    from app.lib.component.ui.main.waveform_info import position_for_time

    times = [0, 10, 20, 30]
    assert position_for_time([], 0) is None
    assert position_for_time([5], 5) == 0.0
    assert position_for_time(times, 0) == 0.0
    assert position_for_time(times, 10) == pytest.approx(1.0)
    assert position_for_time(times, 15) == pytest.approx(1.5)
    assert position_for_time(times, 30) == pytest.approx(3.0)
    assert position_for_time(times, 31) is None
    assert position_for_time(times, -1) is None


# ------------------------- скоба пары ---------------------------


def test_pair_events_needs_grid_and_window(qapp):
    """Пара — ближайшая точка сетки в пределах полупериода, точки не делят."""
    from app.lib.component.ui.main.waveform_info import pair_events

    grid = [(0, 0.5), (500_000_000, 0.5)]
    assert pair_events([], grid) == []
    assert pair_events([(10, 1.0)], []) == []
    # 15 мс от точки — пара; 800 мс (больше полупериода 250 до ближайшей
    # точки 500) — нет
    assert pair_events([(15_000_000, 1.0)], grid) == [(0, 15_000_000)]
    assert pair_events([(800_000_000, 1.0)], grid) == []
    # одна точка сетки: периода нет, окно не применяется
    assert pair_events([(100_000_000, 1.0)], [(0, 0.5)]) == [(0, 100_000_000)]
    # каждый бит получает свою точку: второй рядом с занятой — без пары
    assert pair_events([(10_000_000, 1.0), (20_000_000, 1.0)], grid) == [
        (0, 10_000_000)
    ]
    both = pair_events([(10_000_000, 1.0), (510_000_000, 1.0)], grid)
    assert both == [(0, 10_000_000), (500_000_000, 510_000_000)]


def _mid_band_diff(widget, before: QImage, after: QImage) -> tuple[int, int] | None:
    """Столбцы, изменившиеся в полосе скобы (чуть ниже оси): (min, max)."""
    mid = widget.height() // 2
    columns = [
        x
        for x in range(widget.width())
        for y in range(mid, min(widget.height(), mid + 13))
        if before.pixelColor(x, y) != after.pixelColor(x, y)
    ]
    if not columns:
        return None
    return min(columns), max(columns)


def _widget_with_pair() -> tuple[WaveformInfo, int, int]:
    """Виджет с двумя точками сетки (период 200 мс) и точками волны.

    Returns:
        (виджет, время первой точки сетки, время второй).
    """
    widget = WaveformInfo()
    widget.resize(300, 100)
    widget.on_waveform_chunk(_chunk([0.1] * 500))
    times = [t_ns for _, t_ns in widget._points]
    first_grid_ns = times[100]
    second_grid_ns = times[300]
    widget.on_generated_beat(0.5, first_grid_ns)
    widget.on_generated_beat(0.5, second_grid_ns)
    return widget, first_grid_ns, second_grid_ns


def test_bracket_absent_without_pair(qapp):
    """Без пары скобы нет: бит вне полупериода обеих точек линию не рисует."""
    widget, _, second_grid_ns = _widget_with_pair()
    try:
        before = _render(widget)
        # 120 мс от точки сетки — больше полупериода (100 мс)
        widget._detected.append((second_grid_ns + 120_000_000, 1.0))
        after = _render(widget)
        assert _mid_band_diff(widget, before, after) is None
    finally:
        widget.deleteLater()


@pytest.mark.parametrize("delta_ms", [-15.0, 15.0])
def test_bracket_length_and_side_follow_delta(qapp, delta_ms):
    """Длина скобы = |Δ| в пикселях, сторона — знак Δ."""
    widget, first_grid_ns, _ = _widget_with_pair()
    try:
        widget._detected.append((first_grid_ns + int(delta_ms * 1_000_000), 1.0))
        before = _render_without_bracket(widget)
        after = _render(widget)
        geometry = widget._pair_geometry(widget.rect(), [t for _, t in widget._points])
        assert len(geometry) == 1
        grid_x, detected_x, delta = geometry[0]
        assert delta == pytest.approx(delta_ms)
        span = _mid_band_diff(widget, before, after)
        assert span is not None, "скоба не нарисована"
        width = span[1] - span[0]
        assert width == pytest.approx(abs(detected_x - grid_x), abs=3.0)
        if delta_ms < 0:
            assert span[1] <= grid_x + 2, "минус Δ — скоба левее линии сетки"
        else:
            assert span[0] <= grid_x + 2, "плюс Δ — скоба правее линии сетки"
    finally:
        widget.deleteLater()


def _render_without_bracket(widget: WaveformInfo) -> QImage:
    """Снимок виджета без скоб: события временно убираются и возвращаются."""
    saved = list(widget._detected)
    widget._detected.clear()
    try:
        return _render(widget)
    finally:
        widget._detected.extend(saved)


def test_pairs_ignore_events_outside_buffer(qapp):
    """Пара с концом вне буфера не рисуется: половину скобы не из чего."""
    widget, first_grid_ns, _ = _widget_with_pair()
    try:
        times = [t_ns for _, t_ns in widget._points]
        widget._detected.append((first_grid_ns + 5_000_000, 1.0))
        future_ns = times[-1] + 50_000_000
        widget._grid.append((future_ns, 0.5))
        widget._detected.append((future_ns + 5_000_000, 1.0))
        geometry = widget._pair_geometry(widget.rect(), times)
        assert len(geometry) == 1, "бит за буфером нарисован как пара"
        assert geometry[0][2] == pytest.approx(5.0)
    finally:
        widget.deleteLater()


# ------------------------- вердикты петли ------------------------


def _widget_with_detected(delta_ms: float = 10.0):
    """Виджет с парой «сетка ↔ распознанный» и временем этого бита."""
    widget, first_grid_ns, _ = _widget_with_pair()
    t_ns = first_grid_ns + int(delta_ms * 1_000_000)
    widget._detected.append((t_ns, 1.0))
    return widget, t_ns


def _top_track_columns_changed(widget, before: QImage, after: QImage) -> list[int]:
    """Столбцы верхней полосы, изменившиеся между снимками."""
    track = _track(widget)
    return [
        x
        for x in range(widget.width())
        if any(before.pixelColor(x, y) != after.pixelColor(x, y) for y in range(track))
    ]


def test_rejected_verdict_dims_marker_and_drops_bracket(qapp):
    """Отклонённый бит: колонка приглушена, скобы нет — сетку он не двигал."""
    widget, t_ns = _widget_with_detected()
    warning = QColor(design_tokens.color("warning_base"))
    try:
        assert _top_track_has_color(widget, warning)
        before = _render(widget)
        widget.on_phase_feedback(
            PhaseFeedbackData(
                t_ns=t_ns, error_ns=-60_000_000, verdict=PhaseVerdict.REJECTED
            )
        )
        assert widget._verdicts[t_ns] is PhaseVerdict.REJECTED
        assert not _top_track_has_color(widget, warning), "колонка осталась яркой"
        after = _render(widget)
        assert _top_track_columns_changed(widget, before, after), "колонка исчезла"
        assert _mid_band_diff(widget, _render_without_bracket(widget), after) is None
        assert (
            widget._pair_geometry(widget.rect(), [t for _, t in widget._points]) == []
        )
    finally:
        widget.deleteLater()


def test_relocked_verdict_paints_danger_and_drops_bracket(qapp):
    """Ре-лок: колонка danger_base (петля потеряла фазу), скобы тоже нет."""
    widget, t_ns = _widget_with_detected()
    warning = QColor(design_tokens.color("warning_base"))
    danger = QColor(design_tokens.color("danger_base"))
    try:
        widget.on_phase_feedback(
            PhaseFeedbackData(
                t_ns=t_ns, error_ns=200_000_000, verdict=PhaseVerdict.RELOCKED
            )
        )
        assert _top_track_has_color(widget, danger)
        assert not _top_track_has_color(widget, warning)
        after = _render(widget)
        assert _mid_band_diff(widget, _render_without_bracket(widget), after) is None
    finally:
        widget.deleteLater()


def test_accepted_feedback_returns_default_marker_and_bracket(qapp):
    """Принятый бит: вердикт не хранится, цвет и скоба — как без вердикта."""
    widget, t_ns = _widget_with_detected()
    warning = QColor(design_tokens.color("warning_base"))
    try:
        widget.on_phase_feedback(
            PhaseFeedbackData(
                t_ns=t_ns, error_ns=-40_000_000, verdict=PhaseVerdict.REJECTED
            )
        )
        assert not _top_track_has_color(widget, warning)
        widget.on_phase_feedback(
            PhaseFeedbackData(
                t_ns=t_ns, error_ns=-4_000_000, verdict=PhaseVerdict.ACCEPTED
            )
        )
        assert t_ns not in widget._verdicts
        assert _top_track_has_color(widget, warning)
        geometry = widget._pair_geometry(widget.rect(), [t for _, t in widget._points])
        assert len(geometry) == 1, "у принятого бита скоба обязана вернуться"
    finally:
        widget.deleteLater()


def test_feedback_for_unknown_beat_is_harmless(qapp):
    """Вердикт по биту, которого нет на оси: paint не падает, пары не ломаются."""
    widget, t_ns = _widget_with_detected()
    try:
        widget.on_phase_feedback(
            PhaseFeedbackData(
                t_ns=t_ns + 7_000_000, error_ns=0, verdict=PhaseVerdict.REJECTED
            )
        )
        _render(widget)
        # чужое время не съело пару настоящего бита
        assert (
            len(widget._pair_geometry(widget.rect(), [t for _, t in widget._points]))
            == 1
        )
    finally:
        widget.deleteLater()


def test_verdicts_are_evicted_with_buffer(qapp):
    """Вердикты уходят вместе с событиями: карта не растёт бесконечно."""
    widget, t_ns = _widget_with_detected()
    try:
        widget.on_phase_feedback(
            PhaseFeedbackData(t_ns=t_ns, error_ns=0, verdict=PhaseVerdict.REJECTED)
        )
        assert t_ns in widget._verdicts
        for _ in range(110):  # 7 с истории при окне 6 с
            widget.on_waveform_chunk(_chunk([0.1] * 64))
        assert not widget._verdicts
    finally:
        widget.deleteLater()


def test_pair_label_only_for_freshest(qapp):
    """Подпись Δ — только у свежей пары: остальные скобы без цифры."""
    widget, first_grid_ns, second_grid_ns = _widget_with_pair()
    try:
        widget._detected.append((first_grid_ns + 10_000_000, 1.0))
        widget._detected.append((second_grid_ns + 20_000_000, 1.0))
        geometry = widget._pair_geometry(widget.rect(), [t for _, t in widget._points])
        assert len(geometry) == 2
        # отрисовка подписывает ровно geometry[-1]; проверяем её Δ
        assert geometry[-1][2] == pytest.approx(20.0)
        assert geometry[0][2] == pytest.approx(10.0)
    finally:
        widget.deleteLater()


# ---------------- цвет OFF_GRID --------------


def _verdict_feedback(t_ns: int, verdict: PhaseVerdict) -> PhaseFeedbackData:
    """Вердикт петли для бита: в этой проверке важен только вид вердикта."""
    return PhaseFeedbackData(t_ns=t_ns, error_ns=330_000_000, verdict=verdict)


def _column_x(widget: WaveformInfo, t_ns: int) -> int:
    """Пиксель тела колонки распознанного бита (ширина маркера 3 px)."""
    from app.lib.component.ui.main.waveform_info import position_for_time

    times = [t for _, t in widget._points]
    position = position_for_time(times, t_ns)
    assert position is not None
    return int(widget._x_for_position(widget.rect(), position, len(times))) + 1


def _column_color(image: QImage, widget: WaveformInfo, t_ns: int) -> QColor:
    """Цвет тела колонки: акцент 1.0 — колонка во всю высоту полосы."""
    return image.pixelColor(_column_x(widget, t_ns), 3)


def test_off_grid_verdict_has_own_color_and_no_bracket(qapp):
    """OFF_GRID: яркий text_secondary, скобы нет — суб-бит сетку не двигал."""
    widget, t_ns = _widget_with_detected()
    secondary = QColor(design_tokens.color("text_secondary"))
    warning = QColor(design_tokens.color("warning_base"))
    try:
        before = _render(widget)
        widget.on_phase_feedback(_verdict_feedback(t_ns, PhaseVerdict.OFF_GRID))
        assert widget._verdicts[t_ns] is PhaseVerdict.OFF_GRID
        assert _top_track_has_color(widget, secondary), "колонка не в text_secondary"
        assert not _top_track_has_color(widget, warning), "колонка осталась штатной"
        after = _render(widget)
        assert _top_track_columns_changed(
            widget, before, after
        ), "колонка не изменилась"
        assert _mid_band_diff(widget, _render_without_bracket(widget), after) is None
        assert (
            widget._pair_geometry(widget.rect(), [t for _, t in widget._points]) == []
        )
    finally:
        widget.deleteLater()


def test_three_verdicts_are_distinguishable_on_one_frame(qapp):
    """Принят / OFF_GRID / отклонён — три разных цвета на одном кадре."""
    widget = WaveformInfo()
    widget.resize(300, 100)
    try:
        widget.on_waveform_chunk(_chunk([0.1] * 500))
        times = [t for _, t in widget._points]
        accepted_ns, off_grid_ns, rejected_ns = times[60], times[150], times[240]
        for t_ns in (accepted_ns, off_grid_ns, rejected_ns):
            widget._detected.append((t_ns, 1.0))
        widget.on_phase_feedback(_verdict_feedback(off_grid_ns, PhaseVerdict.OFF_GRID))
        widget.on_phase_feedback(_verdict_feedback(rejected_ns, PhaseVerdict.REJECTED))
        image = _render(widget)
        accepted = _column_color(image, widget, accepted_ns)
        off_grid = _column_color(image, widget, off_grid_ns)
        rejected = _column_color(image, widget, rejected_ns)
        assert accepted == QColor(design_tokens.color("warning_base"))
        assert off_grid == QColor(design_tokens.color("text_secondary"))
        # отклонён — тот же токен, но приглушённый: темнее суб-бита
        assert rejected.value() < off_grid.value()
        names = {accepted.name(), off_grid.name(), rejected.name()}
        assert len(names) == 3, f"цвета слились: {names}"
    finally:
        widget.deleteLater()
