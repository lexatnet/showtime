"""WaveformInfo: осциллограмма аудиопотока.

Волна занимает всю высоту виджета: 0 — середина, 1 — верхняя или нижняя
грань; грань виджета и есть максимум амплитуды. Поверх волны лежат
градиентные затемнённые полосы меток (24 px сверху и снизу), поверх них —
колонки битов; сетка по точкам таймлайна рисуется поверх волны, чтобы её не
съедал плотный сигнал.

Две полосы меток: сверху распознанные биты (aubio), снизу генерируемые
(таймлайн). Точка буфера — (значение огибающей, время точки); биты — события
(время, акцент), и обе дорожки раскладываются по ОСИ ВРЕМЕНИ: маркер стоит
там, где его `t_ns` попадает между точками волны. Поэтому на паузе волна и
маркеры замирают вместе (ось считается по содержимому буфера, а не по
часам), а вытесненное старой точкой уходит вместе с ней. Высота колонки =
акцент (8–100 % полосы), яркий торец 5x2 px держит конец шкалы.

Шкалы двух сортов: точки волны — время ЗАХВАТА, время битов и сетки —
акустическое (задержка захвата вычтена в компоненте audio). Общий сдвиг
`capture_latency_ms` (~20 мс, 2–3 px влево от импульса) одинаков у обоих
маркеров, поэтому взаимное положение сетки и распознанного бита — точное:
«ровно» на картинке означает фазу 0.

Каждая пара «распознанный бит ↔ ближайшая точка сетки» соединена светлой
скобой чуть ниже осевой линии (на самой оси лежит волна и съела бы линию):
концы скобы стоят на колонке и на линии сетки, длина — фазовая ошибка в
пикселях, сторона — знак. Цифру Δ подписывает только свежая пара; история
ошибки живёт в чипе в углу.

Вердикт фазовой петли красит колонку распознанного бита: принятый —
`warning_base` (как раньше), отклонённый — приглушённый `text_secondary`,
вызвавший ре-лок — `danger_base`. Отклонённый или ре-локированный бит не
получает пары и скобы: сетку он не двигал, и скоба нарисовала бы ошибку,
которой петля не поверила.

Фон панели рисуется с альфой (по умолчанию 0.5), элементы поверх него —
непрозрачные: виджетный QGraphicsOpacityEffect вдвое резал контраст
маркеров, поэтому не используется.

Перегруз (огибающая выше ``OVERLOAD_THRESHOLD``) красит только СВОЙ участок
волны: красный временной срез (хорда точки на всю полувысоту), а не всю
волну. Порог с гистерезисом ``OVERLOAD_RELEASE``: без него клип на спаде
рассыпался бы в субпиксельные столбики. Волна целиком красной не бывает —
раньше один пик в буфере красил 6 секунд истории.

Данные приходят по AUDIO_CONTROL (signal_waveform) через окно: одна
точка-пик на чанк (~11.6 мс при 44.1 кГц/512) с временем; буфер режется по
времени, а ось — фиксированное окно ``BUFFER_SECONDS`` от времени последней
точки. До заполнения окна волна занимает правую часть и растёт влево, слева
пусто; пропущенные чанки видны как разрыв на оси, а не как сжатие истории,
поэтому «6 секунд» — время, а не число точек.
"""

import logging
from bisect import bisect_left
from collections import deque
from collections.abc import Sequence
from statistics import median

# pylint: disable-next=no-name-in-module
from PySide6.QtCore import QPointF, QRectF, Qt, Slot

# pylint: disable-next=no-name-in-module
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen

# pylint: disable-next=no-name-in-module
from PySide6.QtWidgets import QSizePolicy

from app.lib.component.ui.main.base_layout_widget import BaseLayoutWidget
from app.lib.component.ui.main.phase_delta import PhaseDelta
from app.lib.dto.component.audio_stream.waveform_chunk import WaveformChunkData
from app.lib.dto.component.beats_stream.phase_feedback import (
    PhaseFeedbackData,
    PhaseVerdict,
)
from app.ui import tokens as design_tokens

logger = logging.getLogger(__name__)

BUFFER_SECONDS = 6.0  # длительность окна оси на экране
# чанков в секунду: chunk_size 512 @ 44100 Гц ≈ 86. По факту это верхняя
# граница ёмкости — буфер сам подстраивается (см. on_waveform_chunk),
# а точная частота чанков зависит от источника
CHUNKS_PER_SECOND = 44100 / 512
NS_PER_SECOND = 1_000_000_000
WINDOW_NS = int(BUFFER_SECONDS * NS_PER_SECOND)  # окно оси, нс
# номинальная ёмкость буфера: число точек, которые заполняют окно на
# номинальной частоте чанков. От неё считаются шаг решётки и ширина бина —
# от ФАКТИЧЕСКОГО числа точек они бы «дышали» на неполном буфере
NOMINAL_POINTS = int(BUFFER_SECONDS * CHUNKS_PER_SECOND)
OVERLOAD_THRESHOLD = 0.95  # вход в перегруз: огибающая выше — участок красный
OVERLOAD_RELEASE = 0.90  # выход из перегруза (гистерезис), ниже — снова штатный
TRACK_HEIGHT = 24  # высота полосы меток, px
WAVE_PEN_WIDTH = 1.0  # перо вертикали волны, px: целое — всегда одна колонка
MARKER_WIDTH = 3.0  # ширина колонки метки, px
CAP_WIDTH = 5.0  # ширина торца колонки, px
CAP_HEIGHT = 2.0  # высота торца колонки, px
GRID_ALPHA = 0.25  # сетка битов таймлайна поверх волны
STRIP_EDGE_ALPHA = 0.78  # подложка полосы у края виджета
STRIP_INNER_ALPHA = 0.12  # подложка полосы у границы с волной
MIN_ACCENT_HEIGHT = 0.08  # доля полосы для нулевого акцента
PANEL_ALPHA = 0.5  # альфа фона панели
DELTA_WARNING_MS = 10.0  # |Δ| до — в норме, выше — warning
DELTA_DANGER_MS = 20.0  # |Δ| до — warning, выше — danger
CHIP_FONT_PT = 9  # кегль чипа Δ
CHIP_PADDING = 6.0  # горизонтальный отступ текста чипа, px
CHIP_HEIGHT = 18.0  # высота чипа, px
CHIP_MARGIN = 3.0  # отступ чипа от правого/верхнего края, px
MATCH_WINDOW_FRACTION = 0.5  # пара — ближайшая точка сетки в полупериоде
PAIR_ALPHA = 0.85  # альфа скобы пары (на оси её съедает линия волны)
PAIR_OFFSET = 7.0  # скоба ниже осевой линии, px: ось занята волной
PAIR_TICK = 4.0  # половина высоты засечки на конце скобы, px
PAIR_LABEL_FONT_PT = 8  # кегль подписи Δ у свежей пары
PAIR_LABEL_HEIGHT = 14.0  # высота подписи, px
PAIR_LABEL_GAP = 4.0  # зазор между подписью и скобой, px
# пустой бин, у которого точки соседних бинов разнесены меньше чем на
# 1.5 шага точек, — артефакт решётки (точка перескочила бин), а не пропуск
# данных: соседей соединяем хордой. Пропущенный чанк даёт разрыв в 2 шага
BRIDGE_STEP_FACTOR = 1.5
# вердикты петли живут дольше событий (бит и вердикт едут по разным линкам);
# предел — страховка от роста карты, если чанки не приходят
VERDICT_CAPACITY = 512
# запас точек сверх окна: якорь оси прижат к границе бина и отстаёт от
# свежей точки на бин, поэтому левая колонка окна начинается раньше самой
# старой точки окна. Без запаса она то появлялась, то гасла (на широком
# виджете — до 3/4 кадров)
AXIS_GUARD_POINTS = 12

# точка истории: значение огибающей, время точки (монотонное, нс — время
# захвата, общее для всей волны)
WaveformPoint = tuple[float, int]
# событие бита: время бита (монотонное, нс — акустическое), акцент 0..1
BeatEvent = tuple[int, float]


def position_for_time(
    times: list[int], t_end_ns: int, t_ns: int, overshoot_ns: int = 0
) -> float | None:
    """Доля ОКНА оси (``BUFFER_SECONDS``) для времени события.

    Окно фиксировано и привязано к времени последней точки: левый край —
    ``t_end_ns - BUFFER_SECONDS``, правый — ``t_end_ns``. Пока буфер не полон,
    накопленное занимает правую часть окна и растёт влево, а не растягивается
    на всю ширину: «6 секунд» — время, а не число точек.

    Args:
        times: Времена точек буфера, неубывающие.
        t_end_ns: Время последней точки буфера (правый край окна), нс.
        t_ns: Время события, нс.
        overshoot_ns: Допуск за правый край, нс: якорь оси прижат к границе
            бина и стоит на бин позади свежей точки, поэтому событие этого
            бина обязано сесть на правую колонку, а не исчезнуть.

    Returns:
        Доля окна: ``0.0`` — левый край, ``1.0`` — последняя точка;
        ``None`` — событие вне окна (старше первой точки, за левым краем или
        ещё не захвачено).
    """
    if not times:
        return None
    oldest_ns = max(int(times[0]), int(t_end_ns) - WINDOW_NS)
    if t_ns < oldest_ns or t_ns > t_end_ns + overshoot_ns:
        return None
    if t_ns >= t_end_ns:
        return 1.0
    return (t_ns - (int(t_end_ns) - WINDOW_NS)) / WINDOW_NS


def overload_mask(values: Sequence[float]) -> list[bool]:
    """Маска участка перегруза: точка выше порога с гистерезисом.

    Args:
        values: Огибающая по порядку времени (abs-пики, 0..1).

    Returns:
        Список той же длины: ``True`` — точка в участке перегруза.

    Участок открывается на ``OVERLOAD_THRESHOLD`` и держится, пока значение
    выше ``OVERLOAD_RELEASE``: без гистерезиса спад клипа, проходящий порог
    между двумя точками (шаг ~11.6 мс, на узком виджете это меньше пикселя),
    рвал бы участок на отдельные столбики. Цена гистерезиса — граница
    участка рисуется чуть шире, чем фактическое превышение.
    """
    mask: list[bool] = []
    active = False
    for value in values:
        magnitude = abs(float(value))
        if active:
            active = magnitude > OVERLOAD_RELEASE
        else:
            active = magnitude >= OVERLOAD_THRESHOLD
        mask.append(active)
    return mask


def grid_period_ns(grid: list[BeatEvent]) -> int | None:
    """Период сетки — медиана расстояний между соседними событиями.

    Args:
        grid: События сетки по порядку времени.

    Returns:
        Период в нс; ``None`` — точек меньше двух.

    Брать период из соседних событий, а не из конфига: после смены паттерна
    шаг сетки меняется, и окно из конфига потянуло бы скобу к чужой точке.
    """
    if len(grid) < 2:
        return None
    diffs = [b[0] - a[0] for a, b in zip(grid, grid[1:]) if b[0] > a[0]]
    if not diffs:
        return None
    return int(median(diffs))


def pair_events(
    detected: list[BeatEvent], grid: list[BeatEvent]
) -> list[tuple[int, int]]:
    """Пары «распознанный бит ↔ ближайшая точка сетки».

    Args:
        detected: События распознанных битов (время, акцент).
        grid: События сетки (время, акцент).

    Returns:
        Список ``(время сетки, время распознанного)`` в порядке времени
        распознанного; каждая точка сетки используется не больше одного
        раза. Пара собирается только в пределах полупериода сетки — более
        далёкий бит попарился бы с соседней точкой; пока период неизвестен
        (одна точка сетки), окно не применяется.

    Скоба рисует именно эту пару, поэтому правило обязано совпадать с тем,
    по которому считается чип Δ (`phase_delta`), иначе цифры на картинке и
    в углу разойдутся.
    """
    if not detected or not grid:
        return []
    ordered = sorted(grid, key=lambda event: event[0])
    period = grid_period_ns(ordered)
    window_ns = None if period is None else period * MATCH_WINDOW_FRACTION
    used: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for detected_ns, _ in sorted(detected, key=lambda event: event[0]):
        candidates = [
            (abs(grid_ns - detected_ns), index)
            for index, (grid_ns, _) in enumerate(ordered)
            if index not in used
        ]
        if not candidates:
            continue
        distance, index = min(candidates)
        if window_ns is not None and distance > window_ns:
            continue
        used.add(index)
        pairs.append((ordered[index][0], detected_ns))
    return pairs


class WaveformInfo(BaseLayoutWidget):
    """Осциллограмма: буфер точек огибающей + колонки меток битов."""

    def __init__(self, *args, opacity: float = PANEL_ALPHA, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._panel_alpha = float(opacity)
        self._palette_capacity = 0
        self._points: deque[WaveformPoint] = deque()
        # события битов на оси времени; до первого чанка якоря нет — ждут
        self._detected: deque[BeatEvent] = deque()
        self._grid: deque[BeatEvent] = deque()
        self._unanchored_grid: deque[float] = deque()
        # вердикт петли по времени бита: отклонён / ре-лок (акцепт — по
        # умолчанию, в карте не хранится)
        self._verdicts: dict[int, PhaseVerdict] = {}
        self._phase = PhaseDelta()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        # фон панели полупрозрачный, элементы — непрозрачные; Qt-подложку
        # окна не включаем, иначе она закрасит альфу
        self.setAutoFillBackground(False)

    # ------------------------- data in -----------------------------------

    @Slot(object)
    def on_waveform_chunk(self, chunk: WaveformChunkData) -> None:
        """Чанк из канала: точки огибающей со временем и событие бита."""
        envelope = chunk.envelope
        if not envelope:
            return
        capacity = NOMINAL_POINTS + AXIS_GUARD_POINTS
        if capacity != self._palette_capacity:
            self._palette_capacity = capacity
        t_end_ns = int(chunk.t_end_ns)
        step_ns = int(chunk.step_ns)
        count = len(envelope)
        self._points.extend(
            (float(value), t_end_ns - (count - 1 - index) * step_ns)
            for index, value in enumerate(envelope)
        )
        if chunk.beat_accent is not None:
            # время едет вместе с акцентом; без метки — время конца чанка
            beat_t_ns = chunk.beat_t_ns
            self._detected.append(
                (
                    t_end_ns if beat_t_ns is None else int(beat_t_ns),
                    self._clamp_accent(chunk.beat_accent),
                )
            )
        if self._unanchored_grid:
            # биты пришли до первого чанка: сажаем их на свежую точку
            last_ns = self._points[-1][1]
            for accent in self._unanchored_grid:
                self._grid.append((last_ns, accent))
            self._unanchored_grid.clear()
        self._trim()
        self.update()

    def on_generated_beat(self, accent: float, t_ns: int | None = None) -> None:
        """Маркер сгенерированного таймлайном бита на ось времени.

        Args:
            accent: Акцент бита (зажимается в 0..1).
            t_ns: Плановое время точки сетки; ``None`` (off/tempo) — время
                последней точки буфера, то есть нынешний правый край, как
                было до оси времени.
        """
        clamped = self._clamp_accent(accent)
        if t_ns is None:
            if not self._points:
                self._unanchored_grid.append(clamped)
                return
            t_ns = self._points[-1][1]
        self._grid.append((int(t_ns), clamped))
        self.update()

    def on_phase_feedback(self, feedback: PhaseFeedbackData) -> None:
        """Вердикт фазовой петли по измеренному биту.

        Ключ — время бита: маркер и вердикт приходят по РАЗНЫМ линкам и в
        любом порядке, поэтому карта заполняется по метке, а не по порядку
        прихода. Биту, которого на оси нет (вытеснен из буфера, пришёл до
        первого чанка), вердикт просто не найдётся — ошибки нет.

        Args:
            feedback: Вердикт петли (принят / отклонён / ре-лок / ожидаемый
                суб-бит вне сетки).
        """
        t_ns = int(feedback.t_ns)
        if feedback.verdict == PhaseVerdict.ACCEPTED:
            # принятый бит — обычный цвет маркера; держать его незачем
            self._verdicts.pop(t_ns, None)
            return
        self._verdicts[t_ns] = feedback.verdict
        while len(self._verdicts) > VERDICT_CAPACITY:
            self._verdicts.pop(min(self._verdicts), None)
        self.update()

    def on_grid_beat(self, t_ns: int) -> None:
        """Запомнить точку сетки таймлайна для оценки фазы (монотонные нс)."""
        self._phase.add_grid_point(t_ns)

    def on_detected_beat(self, t_ns: int) -> None:
        """Распознанный бит: спарить с сеткой и обновить чип Δ."""
        if self._phase.add_detected(t_ns) is not None:
            self.update()

    def _delta_color_name(self) -> str | None:
        """Цвет чипа по |Δ|: норма / warning / danger; None — пар нет."""
        value = self._phase.value_ms()
        if value is None:
            return None
        return self._delta_color_for_ms(value)

    @staticmethod
    def _delta_color_for_ms(value: float) -> str:
        """Токен цвета по величине ошибки (та же шкала, что у чипа Δ)."""
        magnitude = abs(value)
        if magnitude <= DELTA_WARNING_MS:
            return "success_base"
        if magnitude <= DELTA_DANGER_MS:
            return "warning_base"
        return "danger_base"

    def _trim(self) -> None:
        """Вытеснить из буфера всё, что старше ``BUFFER_SECONDS``.

        Обрезка по ВРЕМЕНИ, а не по числу точек: точки несут метки, поэтому
        «6 секунд истории» честные при любой частоте дискретизации. Сверху
        остаётся жёсткий предел по числу точек — страховка от буфера, в
        котором время не двигается (одинаковые метки).
        """
        if not self._points:
            return
        columns = self._lattice(self.rect())[1]
        # один бин запаса: левый край окна стоит на границе бина, а якорь
        # отстаёт от свежей точки на бин — без запаса левой колонке не
        # хватает точек и она мигает
        guard_ns = int(self._axis_bin_ns(columns)) if columns >= 2 else 0
        oldest_ns = self._points[-1][1] - WINDOW_NS - guard_ns
        while self._points and self._points[0][1] < oldest_ns:
            self._points.popleft()
        while self._points and len(self._points) > max(2, self._palette_capacity):
            self._points.popleft()
        oldest_ns = self._points[0][1]
        while self._detected and self._detected[0][0] < oldest_ns:
            self._detected.popleft()
        while self._grid and self._grid[0][0] < oldest_ns:
            self._grid.popleft()
        for t_ns in [t for t in self._verdicts if t < oldest_ns]:
            del self._verdicts[t_ns]

    @staticmethod
    def _clamp_accent(value: float) -> float:
        """Акцент в диапазон 0..1 (значение из анализатора — сырое)."""
        return max(0.0, min(float(value), 1.0))

    # ------------------------- paint -------------------------------------

    def paintEvent(self, event) -> None:  # pylint: disable=invalid-name
        """Нарисовать фон, волну, сетку, полосы и колонки меток."""
        painter = QPainter(self)
        try:
            rect = self.rect()
            panel = QColor(design_tokens.color("bg_surface"))
            panel.setAlphaF(self._panel_alpha)
            painter.fillRect(rect, panel)

            mid_y = rect.height() / 2.0
            midline = QColor(design_tokens.color("border_strong"))
            midline.setAlphaF(0.8)
            painter.setPen(QPen(midline, 1.0))
            painter.drawLine(0, int(mid_y), rect.width(), int(mid_y))

            if not self._points:
                return

            points = list(self._points)
            times = [t_ns for _, t_ns in points]
            self._draw_wave(painter, rect, mid_y, points)
            self._draw_grid(painter, rect, times)
            self._draw_strip(painter, rect, top=True)
            self._draw_strip(painter, rect, top=False)
            self._draw_reference(painter, rect)
            self._draw_markers(painter, rect, times)
            self._draw_pairs(painter, rect, times, mid_y)
            self._draw_delta(painter, rect)
        finally:
            painter.end()

    def _track_height(self, rect) -> int:
        """Высота полосы меток: 24 px, но не больше 1/5 виджета."""
        return min(TRACK_HEIGHT, max(4, rect.height() // 5))

    @staticmethod
    def _lattice(rect) -> tuple[int, int]:
        """Шаг и число колонок целочисленной сетки времени.

        Сетка обязана быть равномерной, а ширина виджета на число точек почти
        никогда не делится: если округлять каждый x отдельно, промежутки
        выходят то 1, то 2 px и повторяются с периодом дробной части шага —
        «каждый десятый столбик» и полосы муара. Поэтому целым делается ШАГ,
        а число колонок следует из него: тогда все промежутки одинаковые, а
        неиспользованный остаток (< шага) остаётся у левого края.

        Шаг и колонки считаются от НОМИНАЛЬНОЙ ёмкости (``NOMINAL_POINTS``), а
        не от фактического числа точек: иначе на неполном буфере шаг и ширина
        бина менялись бы с каждым пришедшим чанком.

        Returns:
            ``(шаг в пикселях, число колонок)``.
        """
        span = rect.width() - 1
        if span < 1 or NOMINAL_POINTS < 2:
            return 1, 1
        if span + 1 <= NOMINAL_POINTS:
            # пикселей не больше, чем точек: колонка на каждый пиксель
            return 1, span + 1
        pitch = -(-span // (NOMINAL_POINTS - 1))  # ceil: покрытие не реже данных
        return pitch, span // pitch + 1

    @staticmethod
    def _x_for_position(rect, fraction: float) -> int:
        """Целый пиксель для доли окна оси (0 — левый край, 1 — правый).

        Ось времени — решётка ``_lattice``: все слои (волна, сетка, колонки,
        скобы) идут через эту функцию и стоят на одной колонке. Остаток
        ширины делится пополам между краями, поэтому промежутки между
        колонками равны шагу, а поля по краям — меньше шага.
        """
        pitch, columns = WaveformInfo._lattice(rect)
        if columns < 2:
            return rect.left()
        margin = WaveformInfo._margin(rect, pitch, columns)
        # floor, а не round: волна режет окно на те же бины
        # ``[k/(columns-1), (k+1)/(columns-1))``, и метка обязана попасть в
        # колонку своего бина, а не в соседнюю
        column = int(max(0.0, min(float(fraction), 1.0)) * (columns - 1))
        return rect.left() + margin + column * pitch

    @staticmethod
    def _margin(rect, pitch: int, columns: int) -> int:
        """Поле по краям решётки: половина остатка ширины (< шага)."""
        return (rect.width() - 1 - (columns - 1) * pitch) // 2

    @staticmethod
    def _axis_end_ns(times: list[int], columns: int) -> int:
        """Правый край окна, прижатый ВНИЗ к целой границе бина.

        Сетка бинов обязана стоять на ФИКСИРОВАННЫХ временах: если якорем
        служит время последней точки, границы бинов каждый чанк
        переставляются и один и тот же max пересчитывается по другому
        набору точек (на узком виджете бин в 1.8 раза шире шага точки).
        Прижатый якорь делает бины неизменными: бит в той же колонке
        сохраняет своё значение, картинка едет влево целыми колонками.
        """
        if columns < 2:
            return int(times[-1])
        bin_ns = WaveformInfo._axis_bin_ns(columns)
        return int((times[-1] // bin_ns) * bin_ns)

    @staticmethod
    def _axis_bin_ns(columns: int) -> float:
        """Ширина бина окна, нс (по числу колонок решётки)."""
        return WINDOW_NS / max(1, columns - 1)

    def _draw_wave(self, painter: QPainter, rect, mid_y: float, points) -> None:
        """Огибающая на всю высоту; границы виджета — максимум амплитуды.

        Волна живёт на равномерной решётке (`_lattice`): целый шаг и одна
        вертикаль 1.0 px (без AA) на колонку. Колонка — временной бин окна
        ``BUFFER_SECONDS`` (``dt = окно / (columns - 1)``), от бина берётся max
        (пик) — при сжатии данные не теряются и не рисуются поверх друг друга.
        Бин без точек не рисуется: пока буфер не полон, слева пусто, а
        пропущенные чанки видны как разрыв, а не как сжатие истории.
        Равномерный шаг принципиален: при округлении каждого x отдельно
        промежутки чередовались 1/2 px и давали муар «каждый десятый столбик».

        Цвет — по маске перегруза ПО КОЛОНКАМ: красный только участок, где
        огибающая вышла за порог, остальное — штатный `accent_base`. Соеди-
        нительная линия между соседями красится, если в участке хотя бы один
        из них: иначе граница участка рвалась бы по швам. Перо переставляется
        на смене цвета, а не на каждой колонке.
        """
        values = [value for value, _ in points]
        times = [t_ns for _, t_ns in points]
        mask = overload_mask(values)
        normal_pen = QPen(QColor(design_tokens.color("accent_base")))
        normal_pen.setWidthF(WAVE_PEN_WIDTH)
        danger_pen = QPen(QColor(design_tokens.color("danger_base")))
        danger_pen.setWidthF(WAVE_PEN_WIDTH)
        overloaded: bool | None = None

        pitch, columns = self._lattice(rect)
        left = rect.left() + self._margin(rect, pitch, columns)
        amplitude = mid_y - 1.0
        # пустой бин бывает двух сорта: решётка уже шага точек (шаг точки на
        # волос больше ширины бина — точка перескакивает бин) и реальный
        # пропуск данных. Артефакт заполняется интерполяцией между соседями,
        # пропуск остаётся разрывом; отличаем по времени между точками
        bridge_ns = int(self._point_step_ns(times) * BRIDGE_STEP_FACTOR)
        cells = self._column_cells(times, values, mask, columns)
        strokes = self._bridge_columns(cells, bridge_ns)

        previous_index: int | None = None
        previous_top: QPointF | None = None
        previous_bottom: QPointF | None = None
        previous_over = False
        for index, value, over in strokes:
            xf = float(left + index * pitch)
            current_top = QPointF(xf, mid_y - value * amplitude)
            current_bottom = QPointF(xf, mid_y + value * amplitude)
            # соединяем только соседние колонки: дыра после пропуска данных
            # остаётся разрывом (соседние точки разнесены на два шага и больше)
            if (
                previous_index is not None
                and index == previous_index + 1
                and previous_top is not None
                and previous_bottom is not None
            ):
                segment_over = over or previous_over
                if segment_over is not overloaded:
                    painter.setPen(danger_pen if segment_over else normal_pen)
                    overloaded = segment_over
                painter.drawLine(previous_top, current_top)
                painter.drawLine(previous_bottom, current_bottom)
            if over is not overloaded:
                painter.setPen(danger_pen if over else normal_pen)
                overloaded = over
            painter.drawLine(current_top, current_bottom)
            previous_index, previous_top, previous_bottom, previous_over = (
                index,
                current_top,
                current_bottom,
                over,
            )

    def _column_cells(
        self,
        times: list[int],
        values: list[float],
        mask: list[bool],
        columns: int,
    ) -> list[tuple[float, bool, int, int] | None]:
        """Точки по временным бинам окна: на колонку — пик бина.

        Args:
            times: Времена точек буфера (неубывающие).
            values: Огибающая по порядку времени.
            mask: Маска перегруза той же длины.
            columns: Число колонок решётки.

        Returns:
            Список по колонкам: ``None`` (в бине нет точек) или
            ``(пик амплитуды, перегруз, время первой точки, время последней)``.
        """
        n = len(values)
        if columns < 2:
            return [(max(values), any(mask), times[0], times[-1])]
        t_end_ns = WaveformInfo._axis_end_ns(times, columns)
        start_ns = t_end_ns - WINDOW_NS
        dt_ns = WINDOW_NS / (columns - 1)
        cells: list[tuple[float, bool, int, int] | None] = []
        for column in range(columns):
            lo_ns = start_ns + column * dt_ns
            lo = min(bisect_left(times, lo_ns), n - 1)
            hi = bisect_left(times, lo_ns + dt_ns)
            if lo >= hi:
                cells.append(None)
                continue
            cells.append(
                (max(values[lo:hi]), any(mask[lo:hi]), times[lo], times[hi - 1])
            )
        return cells

    @staticmethod
    def _bridge_columns(
        cells: list[tuple[float, bool, int, int] | None], bridge_ns: int
    ) -> list[tuple[int, float, bool]]:
        """Заполнить пустые бины-артефакты интерполяцией между соседями.

        Колонок ровно столько, сколько точек на номинале, поэтому две точки
        иногда делят одну колонку, а соседняя остаётся пустой. Такой бин —
        свойство решётки, а не данных: он заполняется линейной интерполяцией
        между соседними бинами, иначе на волне мигают пропавшие колонки.
        Пустой бин после ПРОПУСКА данных (соседние точки разнесены больше чем
        на ``bridge_ns``) не заполняется — на оси остаётся разрыв.

        Args:
            cells: Бины по колонкам (``None`` — пусто).
            bridge_ns: Предел разрыва времени для заполнения, нс.

        Returns:
            Список ``(номер колонки, значение, перегруз)`` по порядку.
        """
        strokes: list[tuple[int, float, bool]] = []
        previous: tuple[int, float, bool, int] | None = None
        for index, cell in enumerate(cells):
            if cell is None:
                continue
            value, over, first_ns, last_ns = cell
            if previous is not None:
                prev_index, prev_value, prev_over, prev_last_ns = previous
                span = index - prev_index
                if span > 1 and first_ns - prev_last_ns <= bridge_ns:
                    for step in range(1, span):
                        fraction = step / span
                        strokes.append(
                            (
                                prev_index + step,
                                prev_value + (value - prev_value) * fraction,
                                prev_over or over,
                            )
                        )
            strokes.append((index, value, over))
            previous = (index, value, over, last_ns)
        return strokes

    @staticmethod
    def _point_step_ns(times: list[int]) -> int:
        """Оценка шага точек буфера — медиана расстояний между соседями, нс.

        Нужна, чтобы отличить пустой бин-артефакт (шаг точки чуть больше ширины
        бина) от настоящего пропуска данных: у артефакта соседние точки
        разнесены на ОДИН шаг, у пропущенного чанка — на два и больше.
        Медиана устойчива к самим пропускам и к пачкам пришедших чанков.
        """
        diffs = [right - left for left, right in zip(times, times[1:]) if right > left]
        if not diffs:
            return WINDOW_NS // max(1, NOMINAL_POINTS)
        return max(1, int(median(diffs)))

    def _draw_grid(self, painter: QPainter, rect, times: list[int]) -> None:
        """Сетка по точкам сетки таймлайна — поверх волны, по оси времени."""
        color = QColor(design_tokens.color("text_secondary"))
        color.setAlphaF(GRID_ALPHA)
        painter.setPen(QPen(color, 1.0))
        columns = self._lattice(rect)[1]
        t_end_ns = self._axis_end_ns(times, columns)
        overshoot = int(self._axis_bin_ns(columns) + 0.5)
        for t_ns, _ in self._grid:
            fraction = position_for_time(times, t_end_ns, t_ns, overshoot)
            if fraction is None:
                continue  # ещё не захвачено или уже вытеснено
            x = self._x_for_position(rect, fraction)
            painter.drawLine(x, rect.top(), x, rect.bottom())

    def _draw_strip(self, painter: QPainter, rect, top: bool) -> None:
        """Градиентная подложка полосы меток поверх волны."""
        track = self._track_height(rect)
        base = QColor(design_tokens.color("bg_base"))
        edge = QColor(base)
        edge.setAlphaF(STRIP_EDGE_ALPHA)
        inner = QColor(base)
        inner.setAlphaF(STRIP_INNER_ALPHA)
        outer_y = 0.0 if top else float(rect.height())
        inner_y = float(track) if top else float(rect.height() - track)
        gradient = QLinearGradient(0, outer_y, 0, inner_y)
        gradient.setColorAt(0.0, edge)
        gradient.setColorAt(1.0, inner)
        strip = (
            QRectF(0, 0, rect.width(), track)
            if top
            else QRectF(0, rect.height() - track, rect.width(), track)
        )
        painter.fillRect(strip, gradient)

    def _draw_reference(self, painter: QPainter, rect) -> None:
        """Репер максимума акцента — внутренний край полосы."""
        track = self._track_height(rect)
        color = QColor(design_tokens.color("text_secondary"))
        color.setAlphaF(0.5)
        painter.setPen(QPen(color, 1.0))
        painter.drawLine(0, track - 1, rect.width(), track - 1)
        painter.drawLine(
            0, rect.height() - track + 1, rect.width(), rect.height() - track + 1
        )

    def _detected_color(self, t_ns: int) -> QColor:
        """Цвет колонки распознанного бита по вердикту петли.

        Принятый (или вердикта нет) — штатный `warning_base`; отклонённый
        приглушён до уровня сетки (сетку он не двигал); ре-лок — `danger_base`
        (петля потеряла фазу, это редкое событие и должно бросаться в глаза);
        ``OFF_GRID`` (ожидаемый суб-бит при защёлке уровня) — тот же
        `text_secondary`, но непрозрачный: сетка в порядке, музыка в порядке,
        отличается от «отклонён» яркостью, а от «принят» — цветом.
        """
        verdict = self._verdicts.get(t_ns)
        if verdict == PhaseVerdict.REJECTED:
            color = QColor(design_tokens.color("text_secondary"))
            color.setAlphaF(GRID_ALPHA)
            return color
        if verdict == PhaseVerdict.OFF_GRID:
            return QColor(design_tokens.color("text_secondary"))
        if verdict == PhaseVerdict.RELOCKED:
            return QColor(design_tokens.color("danger_base"))
        return QColor(design_tokens.color("warning_base"))

    def _draw_markers(self, painter: QPainter, rect, times: list[int]) -> None:
        """Колонки акцента: верхняя — распознанные, нижняя — генерируемые.

        Высота колонки — акцент бита (8–100 % полосы), ширина постоянная:
        позиция метки по времени не должна зависеть от силы удара. Обе
        дорожки раскладываются по оси времени, поэтому их взаимное
        положение читается как фазовая ошибка. Цвет верхней колонки —
        вердикт петли по этому биту.
        """
        track = self._track_height(rect)
        columns = self._lattice(rect)[1]
        t_end_ns = self._axis_end_ns(times, columns)
        overshoot = int(self._axis_bin_ns(columns) + 0.5)
        for t_ns, accent in self._detected:
            fraction = position_for_time(times, t_end_ns, t_ns, overshoot)
            if fraction is None:
                continue  # ещё не захвачено или уже вытеснено
            self._draw_column(
                painter,
                rect,
                track,
                self._x_for_position(rect, fraction),
                accent,
                top=True,
                color=self._detected_color(t_ns),
            )
        grid_color = QColor(design_tokens.color("accent_hover"))
        for t_ns, accent in self._grid:
            fraction = position_for_time(times, t_end_ns, t_ns, overshoot)
            if fraction is None:
                continue
            self._draw_column(
                painter,
                rect,
                track,
                self._x_for_position(rect, fraction),
                accent,
                top=False,
                color=grid_color,
            )

    @staticmethod
    def _draw_column(
        painter: QPainter,
        rect,
        track: int,
        x: int,
        accent: float,
        *,
        top: bool,
        color: QColor,
    ) -> None:
        """Одна колонка акцента с торцом у своего края полосы."""
        height = max(
            2.0, track * (MIN_ACCENT_HEIGHT + (1.0 - MIN_ACCENT_HEIGHT) * accent)
        )
        y = 0.0 if top else rect.height() - height
        painter.fillRect(QRectF(x, y, MARKER_WIDTH, height), color)
        cap_y = y + height - CAP_HEIGHT if top else y
        painter.fillRect(
            QRectF(x - (CAP_WIDTH - MARKER_WIDTH) / 2.0, cap_y, CAP_WIDTH, CAP_HEIGHT),
            color,
        )

    def _pair_geometry(self, rect, times: list[int]) -> list[tuple[int, int, float]]:
        """Геометрия пар «сетка ↔ распознанный» для отрисовки.

        Args:
            rect: Прямоугольник виджета.
            times: Времена точек буфера (неубывающие).

        Returns:
            Список ``(x сетки, x распознанного, Δ в мс)`` в порядке времени
            распознанного бита. Пары, у которых хоть один конец вне буфера,
            не попадают: рисовать половину скобы нечем. Биты с вердиктом
            «отклонён» / «ре-лок» / «ожидаемый суб-бит» (``OFF_GRID``) пар не
            образуют вовсе — сетку ни один из них не двигал.
        """
        columns = self._lattice(rect)[1]
        t_end_ns = self._axis_end_ns(times, columns)
        overshoot = int(self._axis_bin_ns(columns) + 0.5)
        geometry: list[tuple[int, int, float]] = []
        # отклонённые, ре-локированные и суб-биты вне сетки (OFF_GRID) сетку
        # не двигали — пары у них нет: скоба нарисовала бы ошибку, которой
        # петля не поверила
        accepted = [event for event in self._detected if event[0] not in self._verdicts]
        for grid_ns, detected_ns in pair_events(accepted, list(self._grid)):
            grid_fraction = position_for_time(times, t_end_ns, grid_ns, overshoot)
            detected_fraction = position_for_time(
                times, t_end_ns, detected_ns, overshoot
            )
            if grid_fraction is None or detected_fraction is None:
                continue
            geometry.append(
                (
                    self._x_for_position(rect, grid_fraction),
                    self._x_for_position(rect, detected_fraction),
                    (detected_ns - grid_ns) / 1_000_000,
                )
            )
        return geometry

    def _draw_pairs(
        self, painter: QPainter, rect, times: list[int], mid_y: float
    ) -> None:
        """Скоба пары на оси виджета + подпись Δ у самой свежей пары.

        Скоба — горизонтальная линия от колонки распознанного бита до линии
        его точки сетки с короткими засечками; её длина и есть фазовая
        ошибка в пикселях, сторона — знак (скоба влево от линии сетки —
        распознанный бит раньше плановой точки). Цифру подписывает только
        свежая пара: подписи у всех пар сливаются в кашу на густой сетке, а
        история всё равно видна в чипе Δ.
        """
        geometry = self._pair_geometry(rect, times)
        if not geometry:
            return
        color = QColor(design_tokens.color("text_primary"))
        color.setAlphaF(PAIR_ALPHA)
        painter.setPen(QPen(color, 1.0))
        # скоба ниже оси: на самой оси лежит линия волны и съедает её
        y = min(mid_y + PAIR_OFFSET, rect.height() - PAIR_OFFSET - PAIR_TICK)
        for grid_x, detected_x, _ in geometry:
            painter.drawLine(QPointF(grid_x, y), QPointF(detected_x, y))
            for x in (grid_x, detected_x):
                painter.drawLine(QPointF(x, y - PAIR_TICK), QPointF(x, y + PAIR_TICK))
        self._draw_pair_label(painter, rect, geometry[-1], mid_y)

    def _draw_pair_label(
        self, painter: QPainter, rect, pair: tuple[int, int, float], mid_y: float
    ) -> None:
        """Подпись «Δ +N ms» над скобой свежей пары."""
        grid_x, detected_x, delta_ms = pair
        text = f"Δ {delta_ms:+.0f} ms"
        font = QFont(design_tokens.font_family("mono"))
        font.setPointSize(PAIR_LABEL_FONT_PT)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(text) + 2 * CHIP_PADDING
        left = (grid_x + detected_x) / 2.0 - width / 2.0
        left = max(0.0, min(left, rect.width() - width))
        top = mid_y - PAIR_LABEL_GAP - PAIR_LABEL_HEIGHT
        label = QRectF(left, top, width, PAIR_LABEL_HEIGHT)
        background = QColor(design_tokens.color("bg_base"))
        background.setAlphaF(0.85)
        painter.fillRect(label, background)
        painter.setPen(
            QPen(QColor(design_tokens.color(self._delta_color_for_ms(delta_ms))), 1.0)
        )
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_delta(self, painter: QPainter, rect) -> None:
        """Чип фазовой ошибки в правом верхнем углу: «Δ +N ms»."""
        value = self._phase.value_ms()
        color_name = self._delta_color_name()
        if value is None or color_name is None:
            return
        font = QFont(design_tokens.font_family("mono"))
        font.setPointSize(CHIP_FONT_PT)
        painter.setFont(font)
        text = f"Δ {value:+.0f} ms"
        width = painter.fontMetrics().horizontalAdvance(text) + 2 * CHIP_PADDING
        chip = QRectF(
            rect.width() - width - CHIP_MARGIN,
            CHIP_MARGIN,
            width,
            CHIP_HEIGHT,
        )
        background = QColor(design_tokens.color("bg_base"))
        background.setAlphaF(0.9)
        painter.setBrush(background)
        border = QColor(design_tokens.color("border_strong"))
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(chip, 3.0, 3.0)
        painter.setPen(QPen(QColor(design_tokens.color(color_name)), 1.0))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, text)


__all__ = ["WaveformInfo"]
