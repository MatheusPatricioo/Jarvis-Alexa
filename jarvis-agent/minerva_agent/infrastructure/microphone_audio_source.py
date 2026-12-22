import queue
from collections.abc import Iterator
from typing import Any

from minerva_agent.domain.audio_clip import SAMPLE_RATE, AudioClip
from minerva_agent.infrastructure.speech_segmenter import FRAME_BYTES, SpeechSegmenter


class MicrophoneAudioSource:
    """A microphone plugged into the PC, by device name or index (as sounddevice lists them).

    Each extra microphone in the room is one more instance with its own source name.
    """

    def __init__(self, device: str | int | None, segmenter: SpeechSegmenter, source: str) -> None:
        self._device = device
        self._segmenter = segmenter
        self._source = source

    def clips(self) -> Iterator[AudioClip]:
        import sounddevice  # Imported here: it needs PortAudio, which CI machines lack.

        chunks: queue.Queue[bytes] = queue.Queue()

        def on_audio(data: Any, frames: int, time: Any, status: Any) -> None:
            chunks.put(bytes(data))

        with sounddevice.RawInputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            device=self._device,
            blocksize=FRAME_BYTES // 2,
            callback=on_audio,
        ):
            yield from self._segmenter.clips(iter(chunks.get, b""), self._source)
