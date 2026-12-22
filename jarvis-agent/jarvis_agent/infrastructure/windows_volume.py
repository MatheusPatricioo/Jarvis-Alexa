"""The speaker volume through the keyboard's media keys, with no extra library."""

import ctypes
import sys
from collections.abc import Callable

VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
MEDIA_KEYS = {"next": 0xB0, "previous": 0xB1, "play_pause": 0xB3}
KEYEVENTF_KEYUP = 0x0002
STEP_PERCENT = 2  # one media key press moves Windows' volume by 2%
PRESSES_PER_CHANGE = 5  # "aumenta o volume" moves 10%, enough to hear the difference

KeyPresser = Callable[[int], None]


def _press(key: int) -> None:
    if sys.platform != "win32":
        raise OSError("volume keys only work on Windows")
    ctypes.windll.user32.keybd_event(key, 0, 0, 0)
    ctypes.windll.user32.keybd_event(key, 0, KEYEVENTF_KEYUP, 0)


def press_media_key(name: str) -> None:
    """play_pause, next or previous, for whatever app is playing."""
    _press(MEDIA_KEYS[name])


class WindowsMediaKeyVolume:
    """shortcut: media keys cannot read the volume or the mute state, so an exact level is
    reached by going to 0 and back up in 2% steps; use IAudioEndpointVolume (pycaw) if it
    is ever a dependency."""

    def __init__(self, press: KeyPresser = _press) -> None:
        self._press = press

    def up(self) -> None:
        self._repeat(VK_VOLUME_UP, PRESSES_PER_CHANGE)

    def down(self) -> None:
        self._repeat(VK_VOLUME_DOWN, PRESSES_PER_CHANGE)

    def unmute(self) -> None:
        # Any volume key unmutes; up then down leaves the level where it was.
        self._press(VK_VOLUME_UP)
        self._press(VK_VOLUME_DOWN)

    def mute(self) -> None:
        # The mute key toggles, so first make sure it is not muted already.
        self.unmute()
        self._press(VK_VOLUME_MUTE)

    def set_level(self, percent: int) -> None:
        self._repeat(VK_VOLUME_DOWN, 100 // STEP_PERCENT)
        self._repeat(VK_VOLUME_UP, round(percent / STEP_PERCENT))

    def _repeat(self, key: int, times: int) -> None:
        for _ in range(times):
            self._press(key)
