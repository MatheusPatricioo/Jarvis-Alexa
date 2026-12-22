import ctypes
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from ctypes import wintypes

VK_ESCAPE = 0x1B
MOVED_PX = 40


def escape_was_pressed() -> bool:
    """Esc is down now, or was pressed since the last check (Windows only)."""
    if sys.platform != "win32":
        return False
    return bool(ctypes.windll.user32.GetAsyncKeyState(VK_ESCAPE) & 0x8001)


def cursor_position() -> tuple[int, int]:
    if sys.platform != "win32":
        return (0, 0)
    point = wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
    return (point.x, point.y)


class UserStopSwitch:
    """Stops Pilot when the user presses Esc or moves the mouse themselves.

    A watcher thread checks every `interval_s`. Inside paused() (Pilot's own clicks and
    keys, or a question box) nothing counts; afterwards the mouse's new place is the start.
    """

    def __init__(
        self,
        escape_pressed: Callable[[], bool] = escape_was_pressed,
        cursor: Callable[[], tuple[int, int]] = cursor_position,
        interval_s: float = 0.03,
    ) -> None:
        self._escape_pressed = escape_pressed
        self._cursor = cursor
        self._interval_s = interval_s
        self._lock = threading.Lock()
        self._stopped = False
        self._paused = 0
        self._origin = (0, 0)
        self._running = threading.Event()

    def start(self) -> None:
        with self._lock:
            self._stopped, self._paused = False, 0
            self._rebase()
        self._running.set()
        threading.Thread(target=self._watch, daemon=True, name="pilot-stop").start()

    def end(self) -> None:
        self._running.clear()

    def stop_requested(self) -> bool:
        with self._lock:
            return self._stopped

    @contextmanager
    def paused(self) -> Iterator[None]:
        with self._lock:
            self._paused += 1
        try:
            yield
        finally:
            with self._lock:
                self._paused -= 1
                if not self._paused:
                    self._rebase()

    def poll_once(self) -> None:
        with self._lock:
            if self._paused or self._stopped:
                return
            x, y = self._cursor()
            moved = abs(x - self._origin[0]) + abs(y - self._origin[1]) > MOVED_PX
            if self._escape_pressed() or moved:
                self._stopped = True

    def _rebase(self) -> None:
        self._origin = self._cursor()
        self._escape_pressed()  # forget a press that happened while paused

    def _watch(self) -> None:
        while self._running.is_set():
            self.poll_once()
            time.sleep(self._interval_s)
