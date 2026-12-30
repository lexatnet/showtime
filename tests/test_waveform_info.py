"""Тесты WaveformInfo: буфер, paint, конфиг-интеграция, канал UI."""

import pytest

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPoint as _QPoint

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QImage, QPainter

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QApplication

from app.lib.component.ui.main.waveform_info import (
    BRIDGE_STEP_FACTOR,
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


# шаг точки — номинальный (86 чанков/с): 516 точек ≈ 6 с окна. С шагом 1 мс
# буфер ёмкостью 516 точек покрывал бы 0.5 с и волна занимала 8 % ширины —
# пиксельные проверки теряют смысл
_CHUNK_STEP_NS = 11_650_000
_WINDOW_NS = 6_000_000_000
_FULL_POINTS = 516  # точек на полное окно оси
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


def _times(widget) -> list[int]:
    """Времена точек буфера по порядку."""
    return [t_ns for _, t_ns in widget._points]


def _x_of(widget, t_ns: int) -> int:
    """Пиксель колонки, на которую ось времени кладёт это время."""
    from app.lib.component.ui.main.waveform_info import position_for_time

    times = _times(widget)
    columns = widget._lattice(widget.rect())[1]
    fraction = position_for_time(
        times,
        widget._axis_end_ns(times, columns),
        t_ns,
        int(widget._axis_bin_ns(columns) + 0.5),
    )
    assert fraction is not None, f"время {t_ns} вне окна оси"
    return widget._x_for_position(widget.rect(), fraction)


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
    widget.on_waveform_chunk(_chunk([0.5] * 10))
    widget.on_waveform_chunk(_chunk([0.2] * 10))
    assert len(widget._points) == 20
    # прогнать сильно больше окна (40 чанков ≈ 30 с истории) — старые вытесняются
    for _ in range(40):
        widget.on_waveform_chunk(_chunk([0.9] * 64))
    assert len(widget._points) <= widget._palette_capacity
    times = _times(widget)
    # окно оси: история зажата шестью секундами, а не числом точек; сверху
    # один бин запаса — левый край окна стоит на границе бина и начинается
    # раньше самой старой точки окна
    columns = widget._lattice(widget.rect())[1]
    assert times[-1] - times[0] <= _WINDOW_NS + int(widget._axis_bin_ns(columns))
    assert times[0] >= times[-1] - _WINDOW_NS - int(widget._axis_bin_ns(columns))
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
    """Полное окно в перегрузе — красная по всей ширине (бывшее поведение)."""
    widget.on_waveform_chunk(_chunk([1.0] * _FULL_POINTS))
    danger = _danger_columns(widget)
    # полное окно занимает всю ширину — краснота от края до края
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
    quiet = [0.1] * 246
    loud = [1.0] * 24
    widget.on_waveform_chunk(_chunk(quiet + loud + quiet))
    danger = _danger_columns(widget)
    assert danger
    times = _times(widget)
    rect = widget.rect()
    pitch, _columns = widget._lattice(rect)
    # участок + колонка/линия по краям (границы бинов и соединительные линии)
    first = _x_of(widget, times[246])
    last = _x_of(widget, times[269])
    assert min(danger) >= first - pitch - 2
    assert max(danger) <= last + pitch + 3


def test_wave_strokes_same_width_integer_columns(qapp):
    """Штрихи одной ширины, число колонок — по решётке времени."""
    widget = WaveformInfo()
    widget.resize(800, 100)
    accent = QColor(design_tokens.color("accent_base"))
    try:
        widget.on_waveform_chunk(_chunk([0.5] * _FULL_POINTS))
        image = _render(widget)
        row = widget.height() // 2
        runs = _row_runs_for(image, widget, row, accent)
        assert set(runs) == {1}, f"ширина штриха гуляет: {sorted(set(runs))}"
        _pitch, columns = widget._lattice(widget.rect())
        assert len(runs) == columns, "колонок должно быть ровно по решётке"
    finally:
        widget.deleteLater()


def test_wave_gaps_are_uniform(qapp):
    """Полное окно: промежутки между штрихами — по целому шагу решётки."""
    for width in (400, 567, 800, 1200):
        widget = WaveformInfo()
        widget.resize(width, 100)
        try:
            widget.on_waveform_chunk(_chunk([0.5] * _FULL_POINTS))
            image = _render(widget)
            row = widget.height() // 2
            lit = _lit_columns(image, widget, row)
            pitch, columns = widget._lattice(widget.rect())
            steps = [right - left for left, right in zip(lit, lit[1:])]
            assert len(lit) == columns, f"W={width}: колонок {len(lit)} != {columns}"
            assert set(steps) == {pitch}, f"W={width}: промежутки {set(steps)}"
        finally:
            widget.deleteLater()


def test_wave_collapses_points_into_column_peak(qapp):
    """Точки, севшие в один временной бин узкого виджета, свёрнуты в max."""
    widget = WaveformInfo()
    widget.resize(100, 100)
    accent = QColor(design_tokens.color("accent_base"))
    try:
        values = [0.2] * _FULL_POINTS
        values[400] = 0.9
        widget.on_waveform_chunk(_chunk(values))
        image = _render(widget)
        # пик из бина колонки: верх 5.9 засвечивает строку 25, тихие 0.2 — нет
        x = _x_of(widget, _times(widget)[400])
        assert image.pixelColor(x, 25) == accent
        assert image.pixelColor(x + 1, 25) != accent
        # ни одна колонка не пропала и не нарисована дважды
        lit = _lit_columns(image, widget, widget.height() // 2)
        pitch, columns = widget._lattice(widget.rect())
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
    for _ in range(110):  # 110 чанков × 64 точки ≈ 80 с — событие вытесняется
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
    for _ in range(110):  # 110 чанков × 64 точки ≈ 80 с — событие вытесняется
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
    """Границы виджета — максимум амплитуды: пик 1.0 виден в полосе меток.

    Единственная точка — это время последней точки, то есть ПРАВЫЙ край окна:
    до заполнения буфера волна стоит справа, а не растянута на всю ширину.
    """
    widget = WaveformInfo()
    widget.resize(200, 100)
    try:
        widget.on_waveform_chunk(_chunk([1.0]))
        image = _render(widget)
        # волна рисуется в последнем столбце; полоса затемняет её, но столбец
        # с сигналом обязан отличаться от пустого столбца той же строки
        right = widget.width() - 1
        assert image.pixelColor(right, 2) != image.pixelColor(
            right - 5, 2
        ), "пик амплитуды 1.0 не доходит до верхней грани"
        assert image.pixelColor(right, 97) != image.pixelColor(
            right - 5, 97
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
        # событие с временем последней точки чанка — ровно в её колонку
        widget.on_generated_beat(0.0, chunk.t_end_ns)
        widget.on_waveform_chunk(_chunk([0.05] * 30))
        image = _render(widget)
        x = _x_of(widget, chunk.t_end_ns)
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
    """Маркер стоит по своему времени: середина окна — середина виджета."""
    widget = WaveformInfo()
    widget.resize(200, 100)
    accent_hover = QColor(design_tokens.color("accent_hover"))
    try:
        chunk = _chunk([0.1] * _FULL_POINTS)
        widget.on_waveform_chunk(chunk)
        times = _times(widget)
        # середина оси — середина виджета (раньше маркер прилипал к последней
        # точке, то есть к правому краю)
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


def test_position_for_time_is_window_fraction(qapp):
    """Позиция по времени — доля ОКНА 6 с от последней точки, а не номер точки."""
    from app.lib.component.ui.main.waveform_info import position_for_time

    t_end = 20_000_000_000
    start = t_end - _WINDOW_NS
    times = [start, start + _WINDOW_NS // 2, t_end]  # 0 с, 3 с, 6 с окна
    assert position_for_time([], t_end, t_end) is None
    assert position_for_time([t_end], t_end, t_end) == 1.0
    assert position_for_time(times, t_end, start) == pytest.approx(0.0)
    assert position_for_time(times, t_end, start + _WINDOW_NS // 4) == pytest.approx(
        0.25
    )
    assert position_for_time(times, t_end, start + _WINDOW_NS // 2) == pytest.approx(
        0.5
    )
    assert position_for_time(times, t_end, t_end) == pytest.approx(1.0)
    # вне окна: старше левого края и ещё не захвачено
    assert position_for_time(times, t_end, start - 1) is None
    assert position_for_time(times, t_end, t_end + 1) is None
    # неполный буфер: событие в окне, но старше первой точки, — не рисуется
    partial = [start + _WINDOW_NS // 3, t_end]
    assert position_for_time(partial, t_end, start + _WINDOW_NS // 6) is None
    assert position_for_time(partial, t_end, partial[0]) == pytest.approx(1.0 / 3.0)


# ------------------------- ось времени окна ------------------------


def test_partial_window_wave_grows_from_right(qapp):
    """1 с данных — волна в правой 1/6 ширины, левая часть пуста (не «дышит»)."""
    widget = WaveformInfo()
    widget.resize(600, 100)
    accent = QColor(design_tokens.color("accent_base"))
    try:
        # 86 точек × 11.65 мс ≈ 1 с
        widget.on_waveform_chunk(_chunk([0.5] * 86))
        image = _render(widget)
        lit = _lit_columns(image, widget, widget.height() // 2, accent)
        assert lit, "волна не нарисована"
        # ось фиксирована: 1 с занимает правую шестую, а не всю ширину
        assert min(lit) >= widget.width() * 5 // 6 - 4, (
            f"волна начинается в {min(lit)} — растянута на всю ширину"
        )
        assert max(lit) >= widget.width() - 4
        assert image.pixelColor(10, widget.height() // 2) != accent
        # второй чанк не сжимает историю: старые точки не сдвинулись влево
        before = {t_ns: _x_of(widget, t_ns) for t_ns in _times(widget)}
        widget.on_waveform_chunk(_chunk([0.5] * 86))
        after = {t_ns: _x_of(widget, t_ns) for t_ns in before}
        drops = [before[t] - after[t] for t in before]
        # ось сдвинулась влево целиком: старые точки едут дружно, без сжатия
        # (разброс в пределах шага решётки — округление доли окна до колонки)
        pitch, _columns = widget._lattice(widget.rect())
        assert all(drop >= 0 for drop in drops)
        assert max(drops) - min(drops) <= pitch, f"история сжалась: {set(drops)}"
    finally:
        widget.deleteLater()


def test_full_window_covers_whole_width(qapp):
    """Полное окно — волна от левого края до правого."""
    widget = WaveformInfo()
    widget.resize(600, 100)
    accent = QColor(design_tokens.color("accent_base"))
    try:
        widget.on_waveform_chunk(_chunk([0.5] * _FULL_POINTS))
        image = _render(widget)
        lit = _lit_columns(image, widget, widget.height() // 2, accent)
        assert min(lit) <= 2, f"левый край пуст: {min(lit)}"
        assert max(lit) >= widget.width() - 3, f"правый край пуст: {max(lit)}"
    finally:
        widget.deleteLater()


def test_missed_chunks_leave_gap_and_keep_history(qapp):
    """Прыжок `t_end` (пропущенные чанки) — разрыв на оси, а не сжатие."""
    widget = WaveformInfo()
    widget.resize(600, 100)
    accent = QColor(design_tokens.color("accent_base"))
    try:
        first = _chunk([0.5] * 300)
        widget.on_waveform_chunk(first)
        old_times = _times(widget)
        before = {t_ns: _x_of(widget, t_ns) for t_ns in old_times}
        span_before = max(before.values()) - min(before.values())
        # второй чанк начинается на 0.5 с позже конца первого: между ними
        # пропущено ~0.28 с — на оси обязана остаться дыра
        chunk = _chunk([0.5] * 20, t_end_ns=first.t_end_ns + 500_000_000)
        widget.on_waveform_chunk(chunk)
        after = {t_ns: _x_of(widget, t_ns) for t_ns in old_times}
        # старые точки не сжались: их суммарный размах на оси прежний
        span_after = max(after.values()) - min(after.values())
        assert span_after == span_before, "пропуск чанков сжал историю"
        image = _render(widget)
        lit = _lit_columns(image, widget, widget.height() // 2, accent)
        gaps = [
            (right - left, left)
            for left, right in zip(lit, lit[1:])
            if right - left > widget._lattice(widget.rect())[0]
        ]
        assert gaps, "разрыва на оси нет — волна вышла сплошной"
        widest = max(gap for gap, _ in gaps)
        assert widest >= 10, f"разрыв всего {widest} px"
        # разрыв стоит ровно там, где нет данных, а не вместо правого края
        assert max(lit) >= widget.width() - 4
    finally:
        widget.deleteLater()


def _wave_columns(widget) -> dict[int, float]:
    """Значение волны по колонкам так, как его строит `_draw_wave`."""
    times = [t for _, t in widget._points]
    values = [v for v, _ in widget._points]
    columns = widget._lattice(widget.rect())[1]
    cells = widget._column_cells(times, values, overload_mask(values), columns)
    bridge_ns = int(widget._point_step_ns(times) * BRIDGE_STEP_FACTOR)
    return {index: value for index, value, _over in widget._bridge_columns(cells, bridge_ns)}


def test_axis_end_is_pinned_to_bin_boundary(qapp):
    """Якорь оси — целая граница бина, а не время свежей точки.

    Свободный якорь переставляет границы бинов на каждом чанке, и один и тот
    же max пересчитывается по другому набору точек — контур волны дрожит.
    """
    widget = WaveformInfo()
    widget.resize(567, 100)
    try:
        widget.on_waveform_chunk(_chunk([0.3] * _FULL_POINTS))
        times = _times(widget)
        columns = widget._lattice(widget.rect())[1]
        bin_ns = widget._axis_bin_ns(columns)
        end = widget._axis_end_ns(times, columns)
        assert end <= times[-1] < end + bin_ns, "якорь ушёл от окна данных"
        ratio = end / bin_ns
        assert abs(ratio - round(ratio)) * bin_ns <= 1.5, "якорь не на границе бина"
    finally:
        widget.deleteLater()


def test_point_inside_bin_does_not_rebin_wave(qapp):
    """Точка, не перешедшая границу бина, не пересобирает колонки волны.

    Иначе история перерисовывается целиком на каждом чанке: бин шире шага
    точки (на узком виджете — вдвое), состав бина гуляет, контур «рёбрами»
    между колонками скачет.
    """
    widget = WaveformInfo()
    widget.resize(567, 100)
    try:
        columns = widget._lattice(widget.rect())[1]
        bin_ns = widget._axis_bin_ns(columns)
        values = [0.2 + 0.5 * ((index * 37) % 11) / 10.0 for index in range(_FULL_POINTS)]
        widget.on_waveform_chunk(_chunk(values))
        times = _times(widget)
        anchor = widget._axis_end_ns(times, columns)
        before = _wave_columns(widget)
        # точка, которая остаётся в том же бине, — якорь не сдвигается
        step_ns = max(1, int(bin_ns - (times[-1] - anchor)) // 2)
        widget.on_waveform_chunk(_chunk([0.5], t_end_ns=times[-1] + step_ns))
        assert widget._axis_end_ns(_times(widget), columns) == anchor
        after = _wave_columns(widget)
        changed = [
            index
            for index in sorted((set(before) & set(after)) - {columns - 1})
            if abs(before[index] - after[index]) > 1e-9
        ]
        assert not changed, f"колонки пересобраны без сдвига оси: {changed[:10]}"
    finally:
        widget.deleteLater()


def test_marker_past_axis_anchor_stays_on_right_column(qapp):
    """Событие свежее якоря оси (до бина вперёд) не исчезает, а едет на правый край."""
    widget = WaveformInfo()
    widget.resize(200, 100)
    accent_hover = QColor(design_tokens.color("accent_hover"))
    try:
        widget.on_waveform_chunk(_chunk([0.1] * 64))
        times = _times(widget)
        columns = widget._lattice(widget.rect())[1]
        anchor = widget._axis_end_ns(times, columns)
        widget.on_generated_beat(1.0, anchor + 1)
        assert _bottom_track_has_color(widget, accent_hover), "маркер за якорем пропал"
    finally:
        widget.deleteLater()


def test_streaming_keeps_left_window_column_lit(qapp):
    """Левый край окна не гаснет: буфер держит бин запаса сверх окна.

    Якорь оси прижат к границе бина, поэтому левая колонка окна начинается
    раньше самой старой точки ровно на бин. Без запаса в буфере она
    появлялась и исчезала на каждом кадре (на широком виджете — в 3/4 кадров).
    """
    widget = WaveformInfo()
    widget.resize(1200, 100)
    accent = QColor(design_tokens.color("accent_base"))
    try:
        t_end = 10_000_000_000
        for _ in range(_FULL_POINTS + 12):
            t_end += _CHUNK_STEP_NS
            widget.on_waveform_chunk(_chunk([0.5], t_end_ns=t_end))
        image = _render(widget)
        lit = _lit_columns(image, widget, widget.height() // 2, accent)
        left = widget._x_for_position(widget.rect(), 0.0)
        assert left in lit, f"левая колонка {left} не нарисована: {lit[:3]}"
    finally:
        widget.deleteLater()


def test_sub_bin_step_does_not_drop_columns(qapp):
    """Шаг точки чуть больше ширины бина не оставляет дыр в волне.

    Ширина виджета подобрана так, что колонок ровно 516, как точек на
    номинале: ``dt = 11.6505 мс`` при шаге точек 11.7 мс. Две точки иногда
    делят колонку, и соседняя остаётся пустой — раньше это было видно как
    мигающие пропавшие колонки при движении волны.
    """
    widget = WaveformInfo()
    widget.resize(1546, 120)
    accent = QColor(design_tokens.color("accent_base"))
    try:
        widget.on_waveform_chunk(
            WaveformChunkData(
                envelope=[0.6] * 500,
                t_end_ns=10_000_000_000,
                step_ns=11_700_000,
                beat_accent=None,
                beat_t_ns=None,
            )
        )
        image = _render(widget)
        lit = _lit_columns(image, widget, widget.height() // 2, accent)
        pitch, columns = widget._lattice(widget.rect())
        assert columns >= 500, "ширина должна давать решётку у номинала"
        assert lit, "волна не нарисована"
        steps = {right - left for left, right in zip(lit, lit[1:])}
        assert steps == {pitch}, f"в волне дыры: {sorted(steps)}"
    finally:
        widget.deleteLater()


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

    Период сетки задаётся ВРЕМЕНЕМ, а не расстоянием в точках: полупериод
    (100 мс) должен быть одинаковым и после перехода оси на доли окна.

    Returns:
        (виджет, время первой точки сетки, время второй).
    """
    widget = WaveformInfo()
    widget.resize(300, 100)
    widget.on_waveform_chunk(_chunk([0.1] * 500))
    times = _times(widget)
    first_grid_ns = times[100]
    second_grid_ns = first_grid_ns + 200_000_000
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
        for _ in range(110):  # 110 чанков × 64 точки ≈ 80 с окна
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
    columns = widget._lattice(widget.rect())[1]
    fraction = position_for_time(
        times,
        widget._axis_end_ns(times, columns),
        t_ns,
        int(widget._axis_bin_ns(columns) + 0.5),
    )
    assert fraction is not None
    return int(widget._x_for_position(widget.rect(), fraction)) + 1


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
