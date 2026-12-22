"""Sends the browser tab that shows a given page to a new address, on Windows.

The browser's window title is the title of its tab in front ("cfg no cs2 em 2026 -
YouTube - Google Chrome"), so a window whose title starts with the page title is showing
that page right now. That window comes to the front, the address bar is selected
(Ctrl+L), the new address is typed and Enter loads it: the same tab, nothing new opened.
The clipboard is not touched.
"""

# Annotations name ctypes.WinDLL, which Linux lacks: tests import this module there.
from __future__ import annotations

import ctypes
import logging
import re
import sys
import time
from ctypes import wintypes

logger = logging.getLogger(__name__)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_CONTROL = 0x11
VK_RETURN = 0x0D
VK_L = 0x4C
# Measured on Chrome (2026-12-21): 0.05/0.03 edited the same tab 14/14 times, 0/0 only 3/6.
FOCUS_WAIT_S = 0.05
ADDRESS_BAR_WAIT_S = 0.03


class _KeyboardInput(ctypes.Structure):
    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    )


class _MouseInput(ctypes.Structure):
    # Only here so the union, and so INPUT, has the size Windows expects.
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    )


class _InputUnion(ctypes.Union):
    _fields_ = (("ki", _KeyboardInput), ("mi", _MouseInput))


class _Input(ctypes.Structure):
    _fields_ = (("type", wintypes.DWORD), ("u", _InputUnion))


def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> _Input:
    return _Input(INPUT_KEYBOARD, _InputUnion(ki=_KeyboardInput(vk, scan, flags, 0, 0)))


def typing_inputs(text: str) -> list[_Input]:
    """Key presses that type `text` as characters, whatever the keyboard layout."""
    inputs = []
    for unit in _utf16_units(text):
        inputs += [_key(scan=unit, flags=KEYEVENTF_UNICODE),
                   _key(scan=unit, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
    return inputs


def _utf16_units(text: str) -> list[int]:
    data = text.encode("utf-16-le")
    return [int.from_bytes(data[i : i + 2], "little") for i in range(0, len(data), 2)]


def title_shows(window_title: str, page_title: str) -> bool:
    # Sites put a notification count first: "(145) cfg no cs2 - YouTube - Google Chrome".
    title = re.sub(r"^\(\d+\+?\) ", "", window_title)
    return title.casefold().startswith(f"{page_title} - ".casefold())


class WindowsBrowserTab:
    def navigate(self, page_title: str, url: str) -> bool:
        if sys.platform != "win32":
            return False
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        window = _find_window(user32, page_title)
        if window is None:
            return False
        if not _bring_to_front(user32, window):
            logger.info("the browser window did not come to the front; opening a new tab")
            return False
        _send(user32, [_key(VK_CONTROL), _key(VK_L), _key(VK_L, flags=KEYEVENTF_KEYUP),
                       _key(VK_CONTROL, flags=KEYEVENTF_KEYUP)])
        time.sleep(ADDRESS_BAR_WAIT_S)
        _send(user32, [*typing_inputs(url), _key(VK_RETURN), _key(VK_RETURN, flags=KEYEVENTF_KEYUP)])
        return True


def _find_window(user32: ctypes.WinDLL, page_title: str) -> int | None:
    found: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def check(window: int, _: int) -> bool:
        if user32.IsWindowVisible(window):
            length = user32.GetWindowTextLengthW(window)
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(window, title, length + 1)
            if title_shows(title.value, page_title):
                found.append(window)
                return False
        return True

    user32.EnumWindows(callback_type(check), 0)
    return found[0] if found else None


def _bring_to_front(user32: ctypes.WinDLL, window: int) -> bool:
    user32.ShowWindow(window, 9 if user32.IsIconic(window) else 5)  # SW_RESTORE / SW_SHOW
    # A background program may not take the focus; sharing input with the window in front
    # for a moment lets it, without pressing any key there.
    kernel32 = ctypes.WinDLL("kernel32")
    front_thread = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    own_thread = kernel32.GetCurrentThreadId()
    attached = front_thread != own_thread and user32.AttachThreadInput(own_thread, front_thread, True)
    try:
        user32.BringWindowToTop(window)
        user32.SetForegroundWindow(window)
    finally:
        if attached:
            user32.AttachThreadInput(own_thread, front_thread, False)
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        if user32.GetForegroundWindow() == window:
            time.sleep(FOCUS_WAIT_S)
            return True
        time.sleep(0.02)
    return False


def _send(user32: ctypes.WinDLL, inputs: list[_Input]) -> None:
    array = (_Input * len(inputs))(*inputs)
    user32.SendInput(len(inputs), array, ctypes.sizeof(_Input))
