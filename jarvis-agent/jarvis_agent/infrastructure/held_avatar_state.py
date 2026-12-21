import threading
import time
from collections.abc import Callable

from jarvis_agent.domain.avatar_state import AvatarState


class HeldAvatarState:
    """The avatar's current state, read by the screen while the voice pipeline writes it.

    A reply stays on screen for `speaking_hold_s` even when idle follows at once; any
    other state replaces it immediately.
    shortcut: a fixed hold because Jarvis has no spoken replies yet; drive SPEAKING from
    the text-to-speech playback once it exists.
    """

    def __init__(
        self, speaking_hold_s: float = 3.0, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._speaking_hold_s = speaking_hold_s
        self._clock = clock
        self._lock = threading.Lock()
        self._state = AvatarState.IDLE
        self._since = clock()

    def show(self, state: AvatarState) -> None:
        with self._lock:
            if state is AvatarState.IDLE and self._is_holding_reply():
                return
            self._state, self._since = state, self._clock()

    def current(self) -> AvatarState:
        with self._lock:
            if self._state is AvatarState.SPEAKING and not self._is_holding_reply():
                self._state = AvatarState.IDLE
            return self._state

    def _is_holding_reply(self) -> bool:
        return (
            self._state is AvatarState.SPEAKING
            and self._clock() - self._since < self._speaking_hold_s
        )
