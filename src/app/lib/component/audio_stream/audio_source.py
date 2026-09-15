"""AudioSource: абстракция захвата PCM (этап 1 плана audio_stream).

Реализации per-platform (компонент не знает про ОС):
- ``SynthAudioSource`` — синтетический клик-трек (тесты, CI без звука);
- реальные источники (PulseAudio monitor / WASAPI loopback) добавляются
  в следующих этапах; интерфейс один: чанки float32 моно заданной частоты.

Формат поставки: ``chunks()`` — генератор numpy-массивов float32 (моно).
Захват в реальном времени делает обёртка компонента (worker-поток).
"""

import time
from collections.abc import Iterator

import numpy as np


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
    """

    def __init__(
        self,
        bpm: float = 120.0,
        sample_rate: int = 44100,
        chunk_size: int = 512,
        amplitude: float = 0.9,
    ) -> None:
        super().__init__(sample_rate=sample_rate, chunk_size=chunk_size)
        self.bpm = float(bpm)
        self.amplitude = float(amplitude)
        self._chunk_index = 0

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
    ) -> None:
        super().__init__(sample_rate=sample_rate, chunk_size=chunk_size)
        self.device = device
        self._process = None

    def start(self) -> None:
        import subprocess

        cmd = [
            "parec",
            "--raw",
            "--format=f32",
            "--rate",
            str(self.sample_rate),
            "--channels=1",
        ]
        if self.device:
            cmd[2:2] = ["--device", self.device]
        self._process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )

    def chunks(self) -> Iterator[np.ndarray]:
        if self._process is None:
            self.start()
        assert self._process is not None and self._process.stdout is not None
        raw_size = self.chunk_size * 4
        while True:
            raw = self._process.stdout.read(raw_size)
            if not raw or len(raw) < raw_size:
                time.sleep(0.005)
                continue
            yield np.frombuffer(raw, dtype=np.float32)

    def stop(self) -> None:
        if self._process is not None:
            self._process.terminate()
            self._process = None


__all__ = [
    "AudioSource",
    "PulseAudioMonitorSource",
    "SynthAudioSource",
]
