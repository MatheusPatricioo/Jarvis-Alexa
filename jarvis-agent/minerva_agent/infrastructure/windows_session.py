"""Whether Windows is locked, so the avatar can rest while nobody can use the PC."""

import ctypes
import sys
import threading
from collections.abc import Callable

DESKTOP_SWITCHDESKTOP = 0x0100
CHECK_EVERY_S = 2.0


def is_session_locked() -> bool:
    """The lock screen owns the input desktop: switching to it is refused while locked."""
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    user32.OpenInputDesktop.restype = ctypes.c_void_p
    desktop = user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
    if not desktop:
        return True
    try:
        return not user32.SwitchDesktop(ctypes.c_void_p(desktop))
    finally:
        user32.CloseDesktop(ctypes.c_void_p(desktop))


def watch_session_lock(
    on_change: Callable[[bool], None], is_locked: Callable[[], bool] = is_session_locked
) -> threading.Thread:
    """Calls `on_change(locked)` on every check; the receiver ignores repeats."""

    def run() -> None:
        stop = threading.Event()
        while not stop.wait(CHECK_EVERY_S):
            on_change(is_locked())

    thread = threading.Thread(target=run, daemon=True, name="minerva-session-lock")
    thread.start()
    return thread
