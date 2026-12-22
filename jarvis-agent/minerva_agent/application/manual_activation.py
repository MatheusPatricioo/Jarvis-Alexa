import threading
import time
from collections.abc import Callable


class ManualActivation:
    """The hotkey stands in for the wake word: the next phrase within `window_s` is for
    Minerva even without "Minerva" in front of it.
    """

    def __init__(self, window_s: float = 10.0, clock: Callable[[], float] = time.monotonic) -> None:
        self._window_s = window_s
        self._clock = clock
        self._lock = threading.Lock()
        self._armed_at: float | None = None

    def arm(self) -> None:
        with self._lock:
            self._armed_at = self._clock()

    def consume(self) -> bool:
        """True once for a phrase heard while armed; the hotkey must be pressed again."""
        with self._lock:
            armed = self._armed_at is not None and not self._expired(self._armed_at)
            self._armed_at = None
            return armed

    def take_expired(self) -> bool:
        """True once when the window ran out with nothing said (the avatar goes idle)."""
        with self._lock:
            if self._armed_at is None or not self._expired(self._armed_at):
                return False
            self._armed_at = None
            return True

    @property
    def is_armed(self) -> bool:
        """Whether a phrase now needs no wake word; unlike consume, changes nothing."""
        with self._lock:
            return self._armed_at is not None and not self._expired(self._armed_at)

    @property
    def window_s(self) -> float:
        return self._window_s

    def _expired(self, armed_at: float) -> bool:
        return self._clock() - armed_at >= self._window_s
