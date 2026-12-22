import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

MAX_TURNS = 6
# A pause this long starts a new conversation: old turns would only confuse the model.
IDLE_S = 300.0


@dataclass(frozen=True)
class Turn:
    said: str
    replied: str


class Conversation:
    """The last few exchanges with the owner, so a follow-up ("e para amanhã?", "abre ele",
    "explica melhor") reaches the model with what it follows. Kept in memory only."""

    def __init__(
        self,
        max_turns: int = MAX_TURNS,
        idle_s: float = IDLE_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_turns = max_turns
        self._idle_s = idle_s
        self._clock = clock
        self._lock = threading.Lock()
        self._turns: list[Turn] = []
        self._last_at = 0.0

    def add(self, said: str, replied: str) -> None:
        with self._lock:
            self._forget_if_idle()
            self._turns = [*self._turns, Turn(said, replied)][-self._max_turns :]
            self._last_at = self._clock()

    def turns(self) -> list[Turn]:
        with self._lock:
            self._forget_if_idle()
            return list(self._turns)

    def _forget_if_idle(self) -> None:
        if self._turns and self._clock() - self._last_at > self._idle_s:
            self._turns = []
