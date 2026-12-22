import threading
import time
from collections.abc import Callable

from minerva_agent.domain.audio_clip import SAMPLE_RATE, AudioClip

BYTES_PER_SECOND = SAMPLE_RATE * 2
KEEP_INTERVALS = 20


class EchoGuard:
    """Minerva must not hear himself: a clip recorded while he was speaking is dropped.

    The microphones keep running (the phone and the PC mics hear the speakers), so each
    clip is checked against the times Minerva spoke. A clip reaches the guard as its closing
    silence (`silence_s`) ends and starts with `pre_roll_s` of audio from before the first
    word, so only the words between are compared; `tail_s` covers the room's echo.
    A "sim" said right after a spoken "confirma?" starts after the speech and is kept.
    """

    def __init__(
        self,
        silence_s: float,
        tail_s: float,
        pre_roll_s: float = 0.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._silence_s = silence_s
        self._pre_roll_s = pre_roll_s
        self._tail_s = tail_s
        self._clock = clock
        self._lock = threading.Lock()
        self._started: float | None = None
        self._spoken: list[tuple[float, float]] = []

    @property
    def speaking(self) -> bool:
        with self._lock:
            return self._started is not None or self._in_tail(self._clock())

    def start(self) -> None:
        with self._lock:
            self._started = self._clock()

    def stop(self) -> None:
        with self._lock:
            if self._started is not None:
                self._spoken = [*self._spoken[-KEEP_INTERVALS:], (self._started, self._clock())]
            self._started = None

    def keep(self, clip: AudioClip) -> bool:
        """False for a clip that overlaps Minerva's own speech."""
        now = self._clock()
        end = now - self._silence_s
        start = now - len(clip.pcm) / BYTES_PER_SECOND + self._pre_roll_s
        with self._lock:
            if self._started is not None and end >= self._started:
                return False
            return not any(
                start < spoken_end + self._tail_s and end > spoken_start
                for spoken_start, spoken_end in self._spoken
            )

    def _in_tail(self, now: float) -> bool:
        return bool(self._spoken) and now < self._spoken[-1][1] + self._tail_s
