import threading
from collections.abc import Callable

import numpy as np

from minerva_agent.domain.errors import SpeechError
from minerva_agent.domain.speech import SpokenAudio

BLOCK_S = 0.03
"""How often the orb gets a new level while Minerva speaks."""
# RMS of loud speech in 16-bit samples, scaled to the 0..1 the orb expects.
LOUD_RMS = 6000.0


def block_level(block: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2))) if block.size else 0.0
    return min(rms / LOUD_RMS, 1.0)


class SoundDevicePlayer:
    """Plays on Windows' default output, block by block, reporting each block's level."""

    def __init__(self, volume: float = 1.0, device: str | int | None = None) -> None:
        self._volume = volume
        self._device = device
        self._stopped = threading.Event()

    def stop(self) -> None:
        self._stopped.set()

    def play(self, audio: SpokenAudio, on_level: Callable[[float], None]) -> None:
        import sounddevice as sd

        samples = np.frombuffer(audio.pcm, dtype="<i2")
        if self._volume != 1.0:
            samples = np.clip(samples * self._volume, -32768, 32767).astype("<i2")
        block = max(int(audio.sample_rate * BLOCK_S), 1)
        self._stopped.clear()
        try:
            with sd.OutputStream(
                samplerate=audio.sample_rate, channels=1, dtype="int16", device=self._device
            ) as stream:
                for start in range(0, len(samples), block):
                    if self._stopped.is_set():
                        stream.abort()
                        return
                    chunk = samples[start : start + block]
                    on_level(block_level(chunk))
                    stream.write(np.ascontiguousarray(chunk))
        except sd.PortAudioError as error:
            raise SpeechError(str(error)) from error
