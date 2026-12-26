"""Калибровка задержки захвата: звук и Qt не нужны.

Модуль держит только логику калибровки: накопление round trip по кликам,
отбраковку выбросов, вычет оценки ``T_out``, профиль устройства и сверку
профиля с текущим устройством. Захват и воспроизведение — снаружи
(``calibration_run``), поэтому вся арифметика проверяется юнит-тестами без
звуковой карты.
"""

import statistics
from dataclasses import dataclass

# клики калибровки: 8 штук через 500 мс — секунд на прогон, выбросы видны
DEFAULT_CLICK_COUNT = 8
DEFAULT_CLICK_INTERVAL_MS = 500.0
# клик в мониторе: порог 25 % от пика (как в эталонных пробах) и защита от
# повторного срабатывания на «звоне» одного удара
CLICK_THRESHOLD_RATIO = 0.25
CLICK_REFRACTORY_MS = 200.0
# выброс: отклонение от медианы больше 3·MAD (в нормальном распределении
# это ≈4σ) — по 8 кликам MAD устойчив к одному-двум промахам захвата
OUTLIER_MAD_FACTOR = 3.0
# MAD не бывает меньше разрешения замера: 2 мс не выбраковывают весь ряд
OUTLIER_MIN_MS = 2.0
# MAD → σ для нормального распределения
MAD_TO_SIGMA = 1.4826

# версия файла калибровки (overlay), не конфига
OVERLAY_VERSION = 1

# методы измерения; 'loopback' — клики в выход через монитор
METHOD_LOOPBACK = "loopback"


@dataclass(frozen=True)
class ClickSample:
    """Один клик калибровки: подача сэмплов и приход в захват."""

    t_submit_ns: int
    t_arrival_ns: int

    @property
    def roundtrip_ms(self) -> float:
        """Round trip клика, мс: подача → приход в монитор."""
        return (self.t_arrival_ns - self.t_submit_ns) / 1e6


@dataclass(frozen=True)
class CalibrationSummary:
    """Итог по кликам: центральное значение, разброс и измеренный ``T_cap``."""

    roundtrip_ms: float
    spread_ms: float
    t_out_ms: float
    t_cap_ms: float
    kept_ms: tuple[float, ...]
    rejected_ms: tuple[float, ...]

    @property
    def rejected(self) -> int:
        """Сколько кликов отбраковано как выбросы."""
        return len(self.rejected_ms)


@dataclass(frozen=True)
class CalibrationProfile:
    """Профиль калибровки для одного устройства (строка overlay-файла)."""

    device_id: str
    source: str
    capture_latency_ms: float
    latency_msec: int
    roundtrip_ms: float
    spread_ms: float
    method: str = METHOD_LOOPBACK
    measured_at: str = ""

    def to_dict(self) -> dict:
        """Сериализовать в JSON-совместимый словарь (ключи — snake_case)."""
        return {
            "device_id": self.device_id,
            "source": self.source,
            "capture_latency_ms": self.capture_latency_ms,
            "latency_msec": self.latency_msec,
            "roundtrip_ms": self.roundtrip_ms,
            "spread_ms": self.spread_ms,
            "method": self.method,
            "measured_at": self.measured_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CalibrationProfile":
        """Собрать профиль из словаря файла; битые обязательные поля — ValueError."""
        try:
            device_id = str(data["device_id"])
            capture_latency_ms = float(data["capture_latency_ms"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"invalid calibration profile: {error}") from error
        return cls(
            device_id=device_id,
            source=str(data.get("source", "pulse")),
            capture_latency_ms=capture_latency_ms,
            latency_msec=int(data.get("latency_msec", 30)),
            roundtrip_ms=float(data.get("roundtrip_ms", capture_latency_ms)),
            spread_ms=float(data.get("spread_ms", 0.0)),
            method=str(data.get("method", METHOD_LOOPBACK)),
            measured_at=str(data.get("measured_at", "")),
        )


def detect_clicks(
    events: list[tuple[int, float]],
    threshold_ratio: float = CLICK_THRESHOLD_RATIO,
    refractory_ms: float = CLICK_REFRACTORY_MS,
) -> list[int]:
    """Времена кликов в захвате по амплитуде: локальные максимумы выше порога.

    Args:
        events: пары (монотонное время, амплитуда) по чанкам.
        threshold_ratio: порог относительно пика всего захвата.
        refractory_ms: окно, в котором повторный пик считается тем же кликом.

    Returns:
        Отсортированные времена кликов, нс.
    """
    if not events:
        return []
    peak = max(amplitude for _, amplitude in events)
    threshold = max(threshold_ratio * peak, 0.005)
    picked: list[int] = []
    last_ns = -(10**18)
    for t_ns, amplitude in sorted(events):
        if amplitude < threshold:
            continue
        if t_ns - last_ns < refractory_ms * 1e6:
            continue
        picked.append(t_ns)
        last_ns = t_ns
    return picked


def reject_outliers(values: list[float]) -> tuple[list[float], list[float]]:
    """Разделить ряд на принятые значения и выбросы (медиана ± 3·MAD).

    MAD устойчив к промахам захвата: один потерянный или пойманный не тем
    фронтом клик не сдвигает границу, в отличие от среднего и σ.
    """
    if not values:
        return [], []
    center = statistics.median(values)
    mad = statistics.median(abs(value - center) for value in values)
    limit = max(OUTLIER_MAD_FACTOR * MAD_TO_SIGMA * mad, OUTLIER_MIN_MS)
    kept = [value for value in values if abs(value - center) <= limit]
    rejected = [value for value in values if abs(value - center) > limit]
    return kept, rejected


def estimate_output_latency_ms(source: str) -> float:
    """Оценка ``T_out`` (буфер вывода) для источника, мс.

    ``T_out`` — путь «наши сэмплы отданы → сэмпл в миксе». На PipeWire через
    pulse-слой API задержки вывода не отдаёт (как и для захвата), поэтому
    оценка — 0 с погрешностью до кванта графа: вызывающий обязан сказать об
    этом в отчёте, а не выдавать 0 за измерение. Windows/WASAPI-путь и
    классический PulseAudio получают своё значение отдельным этапом.
    """
    if source == "synth":
        return 0.0
    return 0.0


def summarize_roundtrips(
    values_ms: list[float], t_out_ms: float = 0.0
) -> CalibrationSummary:
    """Медиана round trip, разброс по принятым кликам и итоговая ``T_cap``.

    Args:
        values_ms: round trip каждого клика, мс.
        t_out_ms: оценка буфера вывода, мс (вычитается из медианы).

    Returns:
        Итог калибровки; ``t_cap_ms = median(round trip) − t_out_ms``.
    """
    if not values_ms:
        raise ValueError("no calibration samples")
    kept, rejected = reject_outliers(values_ms)
    if not kept:
        raise ValueError("all calibration samples rejected as outliers")
    roundtrip = statistics.median(kept)
    spread = statistics.pstdev(kept) if len(kept) > 1 else 0.0
    return CalibrationSummary(
        roundtrip_ms=roundtrip,
        spread_ms=spread,
        t_out_ms=float(t_out_ms),
        t_cap_ms=roundtrip - float(t_out_ms),
        kept_ms=tuple(kept),
        rejected_ms=tuple(rejected),
    )


def pair_clicks(
    submissions_ns: list[int], arrivals_ns: list[int], interval_ms: float
) -> list[ClickSample]:
    """Сопоставить поданные клики с найденными в захвате.

    Клики подаются строго по порядку, поэтому пары строятся жадно: каждому
    приходу — ближайшая ещё не использованная подача в пределах половины
    интервала. Пропущенный захватом клик выпадает из пар, а не сдвигает
    остальные (иначе один промах размазывает весь ряд).
    """
    window_ns = interval_ms * 1e6 / 2.0
    used: set[int] = set()
    samples: list[ClickSample] = []
    for arrival in sorted(arrivals_ns):
        best = None
        best_distance = window_ns
        for index, submit in enumerate(submissions_ns):
            if index in used:
                continue
            distance = abs(arrival - submit)
            if distance <= best_distance:
                best, best_distance = index, distance
        if best is None:
            continue
        used.add(best)
        samples.append(
            ClickSample(t_submit_ns=submissions_ns[best], t_arrival_ns=arrival)
        )
    return samples


def make_profile(
    summary: CalibrationSummary,
    device_id: str,
    source: str,
    latency_msec: int,
    measured_at: str,
    method: str = METHOD_LOOPBACK,
) -> CalibrationProfile:
    """Собрать профиль устройства из итога калибровки."""
    return CalibrationProfile(
        device_id=device_id,
        source=source,
        capture_latency_ms=summary.t_cap_ms,
        latency_msec=int(latency_msec),
        roundtrip_ms=summary.roundtrip_ms,
        spread_ms=summary.spread_ms,
        method=method,
        measured_at=measured_at,
    )


def profile_matches(profile: CalibrationProfile, device_id: str) -> bool:
    """Профиль снят на текущем устройстве (сравнение по идентификатору)."""
    return profile.device_id.strip() == device_id.strip()


def find_profile(
    profiles: list[CalibrationProfile], device_id: str
) -> CalibrationProfile | None:
    """Профиль для устройства; при нескольких записях — последняя снятая."""
    matched = [item for item in profiles if profile_matches(item, device_id)]
    return matched[-1] if matched else None


def choose_capture_latency(
    config_value: float | None,
    profiles: list[CalibrationProfile],
    device_id: str,
) -> tuple[float | None, str]:
    """Эффективное значение задержки захвата и его источник.

    Приоритет — конфиг: что видно в файле, то и работает. Overlay заполняет
    только ``null`` и только для своего устройства; иначе значение остаётся
    ``None`` — вызывающий возьмёт дефолт по типу источника.

    Returns:
        (значение, источник) где источник — ``config``, ``calibration``,
        ``foreign_device`` (профиль есть, но снят на другом устройстве) или
        ``default``.
    """
    if config_value is not None:
        return float(config_value), "config"
    profile = find_profile(profiles, device_id)
    if profile is not None:
        return profile.capture_latency_ms, "calibration"
    if profiles:
        return None, "foreign_device"
    return None, "default"


@dataclass(frozen=True)
class CaptureLatencyState:
    """Эффективное значение задержки захвата и откуда оно взялось.

    Один источник данных для всех поверхностей: диалог калибровки, CLI
    ``--calibrate`` и info-лог загрузки конфига. Формулировки у поверхностей
    свои (UI переводится через gettext, CLI и лог — русский текст без
    каталога), но значение, источник, метод и разброс берутся здесь.
    """

    value: float | None
    origin: str
    default_ms: float | None = None
    profile: CalibrationProfile | None = None

    @property
    def is_applied(self) -> bool:
        """Значение реально работает (конфиг или своя калибровка)."""
        return self.value is not None and self.origin in ("config", "calibration")


def capture_latency_state(
    config_value: float | None,
    profiles: list[CalibrationProfile],
    device_id: str,
    default_ms: float | None = None,
) -> CaptureLatencyState:
    """Собрать состояние «значение + источник» из конфига и профилей overlay."""
    value, origin = choose_capture_latency(config_value, profiles, device_id)
    profile = find_profile(profiles, device_id) if origin == "calibration" else None
    return CaptureLatencyState(
        value=value, origin=origin, default_ms=default_ms, profile=profile
    )


def format_capture_latency_state(state: CaptureLatencyState) -> str:
    """Строка «значение и источник» для CLI и лога (русский, без gettext).

    Для ``calibration`` называется метод измерения и разброс: цифру, снятую
    лупбэком, нельзя выдавать за системное значение.
    """
    if state.origin == "config" and state.value is not None:
        return f"capture_latency_ms {state.value:.2f} мс — из конфига"
    if state.origin == "calibration" and state.profile is not None:
        profile = state.profile
        return (
            f"capture_latency_ms {profile.capture_latency_ms:.2f} мс — из файла "
            f"калибровки (метод {profile.method}, измерено "
            f"{profile.measured_at or '—'}, разброс {profile.spread_ms:.2f} мс)"
        )
    default = (
        f"дефолт по типу источника {state.default_ms:.2f} мс"
        if state.default_ms is not None
        else "дефолт по типу источника"
    )
    if state.origin == "foreign_device":
        return (
            f"capture_latency_ms не применён — калибровка снята на другом "
            f"устройстве; {default}"
        )
    return (
        f"capture_latency_ms не задан — {default}: платформа задержку не "
        "отдаёт, число появляется только калибровкой"
    )


__all__ = [
    "CLICK_REFRACTORY_MS",
    "CLICK_THRESHOLD_RATIO",
    "DEFAULT_CLICK_COUNT",
    "DEFAULT_CLICK_INTERVAL_MS",
    "METHOD_LOOPBACK",
    "OVERLAY_VERSION",
    "CalibrationProfile",
    "CalibrationSummary",
    "CaptureLatencyState",
    "ClickSample",
    "capture_latency_state",
    "choose_capture_latency",
    "detect_clicks",
    "estimate_output_latency_ms",
    "find_profile",
    "format_capture_latency_state",
    "make_profile",
    "pair_clicks",
    "profile_matches",
    "reject_outliers",
    "summarize_roundtrips",
]
