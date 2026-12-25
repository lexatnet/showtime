"""AudioSource: абстракция захвата PCM (этап 1 плана audio_stream).

Реализации per-platform (компонент не знает про ОС):
- ``SynthAudioSource`` — синтетический клик-трек (тесты, CI без звука);
- реальные источники (PulseAudio monitor / WASAPI loopback) добавляются
  в следующих этапах; интерфейс один: чанки float32 моно заданной частоты.

Формат поставки: ``chunks()`` — генератор numpy-массивов float32 (моно).
Захват в реальном времени делает обёртка компонента (worker-поток).
"""

import logging
import subprocess
import time
from collections.abc import Iterator

import numpy as np

# pactl недоступен — warning «один раз» за процесс (AS4)
_PACTL_PROBLEM_WARNED = False

logger = logging.getLogger(__name__)


class AudioSource:
    """Интерфейс источника PCM: непрерывные float32-чанки моно."""

    def __init__(self, sample_rate: int, chunk_size: int) -> None:
        self.sample_rate = int(sample_rate)
        self.chunk_size = int(chunk_size)

    def chunks(self) -> Iterator[np.ndarray]:
        """Генератор чанков float32; endless — пока источник жив."""
        raise NotImplementedError("Subclasses must implement chunks()")

    def start(self) -> None:
        """Инициализация источника (открыть устройство/файл)."""

    def stop(self) -> None:
        """Освободить источник."""


class SynthAudioSource(AudioSource):
    """Синтетический клик-трек заданного BPM — тесты и CI без звука.

    Генерирует декай-клик на каждую долю ``bpm``; продолжительность
    бесконечна (как realtime-захват) — останавливает вызывающий.

    ``paced=True`` отдаёт чанки в темпе реального времени (сон до конца
    чанка): без пейсинга генератор выдаёт ~3000 чанков/с, и метки времени
    получаются нефизичными — для замеров тайминга нужен пейсинг.
    """

    def __init__(
        self,
        bpm: float = 120.0,
        sample_rate: int = 44100,
        chunk_size: int = 512,
        amplitude: float = 0.9,
        paced: bool = False,
    ) -> None:
        super().__init__(sample_rate=sample_rate, chunk_size=chunk_size)
        self.bpm = float(bpm)
        self.amplitude = float(amplitude)
        self.paced = bool(paced)
        self._chunk_index = 0
        self._start_ns = 0

    def start(self) -> None:
        self._chunk_index = 0
        self._start_ns = time.monotonic_ns()

    def chunks(self) -> Iterator[np.ndarray]:
        click_len = int(0.05 * self.sample_rate)  # 50 мс декай
        decay = np.exp(-np.arange(click_len) / (0.012 * self.sample_rate))
        interval = 60.0 / self.bpm  # секунд между битами
        next_beat = 0.0  # позиция следующего клика в секундах от старта
        while True:
            chunk_start = self._chunk_index * self.chunk_size / self.sample_rate
            chunk = np.zeros(self.chunk_size, dtype=np.float32)
            while next_beat < chunk_start + self.chunk_size / self.sample_rate:
                offset = int(round((next_beat - chunk_start) * self.sample_rate))
                if 0 <= offset < self.chunk_size:
                    take = min(click_len - 0, self.chunk_size - offset)
                    if take > 0:
                        chunk[offset : offset + take] += (
                            decay[:take].astype(np.float32) * self.amplitude
                        )
                next_beat += interval
            self._chunk_index += 1
            if self.paced:
                # сон до конца чанка: генератор отдаёт чанк, «поиграв» его
                if not self._start_ns:
                    self._start_ns = time.monotonic_ns()
                deadline_ns = self._start_ns + (
                    self._chunk_index
                    * self.chunk_size
                    * 1_000_000_000
                    // self.sample_rate
                )
                delay_s = (deadline_ns - time.monotonic_ns()) / 1e9
                if delay_s > 0:
                    time.sleep(delay_s)
            yield chunk


class PulseAudioMonitorSource(AudioSource):
    """Захват выходного микса через PulseAudio monitor (Linux).

    Читает `parec --raw` (subprocess) — mono float32 LE. Требует
    установленный pulse-utils; ошибки запуска — в исключении.
    """

    def __init__(
        self,
        sample_rate: int = 44100,
        chunk_size: int = 512,
        device: str | None = None,
        latency_msec: int = 30,
    ) -> None:
        super().__init__(sample_rate=sample_rate, chunk_size=chunk_size)
        self.device = device
        # квант выдачи стрима (node.latency), а НЕ задержка устройства:
        # задаёт пачечность и джиттер прихода чанков. Для фазовой привязки
        # 10 мс (std 3.3 против 10.6 при 30)
        self.latency_msec = max(1, int(latency_msec))
        self._process: subprocess.Popen[bytes] | None = None

    def _warn_unknown_device(self) -> None:
        """Диагностика старта (AS4): device нет среди источников pactl.

        Поведение захвата не меняется: parec с невалидным device умрёт
        сам (worker залогирует «exited»), здесь — понятный warning со
        списком доступных мониторов. pactl недоступен — warning один раз.
        """
        global _PACTL_PROBLEM_WARNED  # pylint: disable=global-statement

        from .audio_sources import list_pulse_sources

        result = list_pulse_sources()
        if result.problem is not None:
            if not _PACTL_PROBLEM_WARNED:
                _PACTL_PROBLEM_WARNED = True
                logger.warning(
                    "audio_stream: cannot verify device %r — %s",
                    self.device,
                    result.problem,
                )
            return
        monitors = [s.name for s in result.sources if s.is_monitor]
        if self.device not in [s.name for s in result.sources]:
            logger.warning(
                "audio_stream: device %r not found among PulseAudio sources; "
                "available monitors: %s (capture may produce no audio — "
                "check ui_main config)",
                self.device,
                monitors or "<none>",
            )

    def start(self) -> None:
        # AS4: device задан и не найден среди источников — понятный warning
        if self.device:
            self._warn_unknown_device()

        # формат: только полные имена вида float32le/s16le — сокращение f32
        # parec отбрасывает с «Invalid sample specification» (stderr молчит
        # в DEVNULL, worker остаётся в пустом цикле)
        cmd = [
            "parec",
            "--raw",
            "--format=float32le",
            "--rate",
            str(self.sample_rate),
            "--channels=1",
        ]
        if self.device:
            cmd[2:2] = ["--device", self.device]
        else:
            # без device parec пишет ДЕФОЛТНЫЙ SOURCE (микрофон!), а не
            # выходной микс — принудительно монитор дефолтного sink'а
            cmd[2:2] = ["--device", "@DEFAULT_MONITOR@"]
        # БЕЗ этого parec буферизует ~2 с (дефолт pacat ради защиты от
        # выпадений) — осциллограмма отстаёт от звука на секунды
        cmd[2:2] = [f"--latency-msec={self.latency_msec}"]
        self._process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def chunks(self) -> Iterator[np.ndarray]:
        if self._process is None:
            self.start()
        process = self._process
        assert process is not None and process.stdout is not None
        raw_size = self.chunk_size * 4
        # parec умер (невалидный формат/устройство) — не крутиться вхолостую
        while process.poll() is None:
            raw = process.stdout.read(raw_size)
            # read() вернулся из-за stop() (stdout закрыт) — выходим
            if raw is None and process.poll() is not None:
                break
            if not raw or len(raw) < raw_size:
                time.sleep(0.002)
                continue
            yield np.frombuffer(raw, dtype=np.float32)
        if process.poll() is not None and process.returncode not in (0, -15):
            logger.error(
                "parec exited with code %s — захват не работает",
                process.returncode,
            )

    def stop(self) -> None:
        """Остановить parec и разблокировать read() воркера.

        terminate() SIGTERM'ит parec — его stdout закрывается, блокирующий
        read() в chunks() возвращается, цикл выходит (request_stop и
        poll()-гвард подстраховывают).
        """
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=2)
            self._process = None


class WasapiLoopbackSource(AudioSource):
    """Захват выходного микса через WASAPI loopback (Windows).

    Библиотека soundcard: loopback-микрофон устройства вывода пишет
    системный микс. device — имя loopback-микрофона (None — дефолтный
    выход). Формат тот же интерфейс: чанки float32 моно.
    """

    def __init__(
        self,
        sample_rate: int = 44100,
        chunk_size: int = 512,
        device: str | None = None,
    ) -> None:
        super().__init__(sample_rate=sample_rate, chunk_size=chunk_size)
        self.device = device
        self._stop_requested = False

    def _pick_microphone(self):
        """Loopback-микрофон по device (None — дефолтный выход)."""
        import soundcard as sc

        loopbacks = sc.all_microphones(include_loopback=True)
        if self.device:
            for mic in loopbacks:
                if mic.name == self.device:
                    return mic
            names = [mic.name for mic in loopbacks]
            logger.warning(
                "audio_stream: device %r not found among WASAPI loopback "
                "captures; available: %s (capture may fail)",
                self.device,
                names or "<none>",
            )
            return None
        # без device — loopback дефолтного выхода (НЕ микрофон, как у parec)
        return sc.get_microphone(sc.default_speaker().id, include_loopback=True)

    def start(self) -> None:
        self._stop_requested = False

    def chunks(self) -> Iterator[np.ndarray]:
        mic = self._pick_microphone()
        if mic is None:
            return
        channels = min(2, len(mic.channels) or 2)
        with mic.recorder(
            samplerate=self.sample_rate,
            channels=channels,
            blocksize=self.chunk_size,
        ) as recorder:
            while not self._stop_requested:
                data = recorder.record(numframes=self.chunk_size)
                if data.size == 0:
                    time.sleep(0.002)
                    continue
                # stereo → моно (усреднение), float32 как у остальных источников
                yield data.mean(axis=1).astype(np.float32)

    def stop(self) -> None:
        """Остановить захват.

        record() ограничен blocksize (~12 мс) — цикл выйдет по флагу
        на следующей итерации.
        """
        self._stop_requested = True


__all__ = [
    "AudioSource",
    "PulseAudioMonitorSource",
    "SynthAudioSource",
    "WasapiLoopbackSource",
]
