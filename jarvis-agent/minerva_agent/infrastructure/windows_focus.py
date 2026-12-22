"""An app that is already open comes to the front instead of opening a second copy.

Focusing adapted from Open Ultron's desktop_control.focus (Apache-2.0, see
third_party/open-ultron).
"""

import ctypes
import logging
import ntpath
import sys
import time
from collections.abc import Callable, Sequence
from ctypes import wintypes

from minerva_agent.application.ports import AppLauncher

logger = logging.getLogger(__name__)

_QUERY_LIMITED_INFORMATION = 0x1000
_SW_RESTORE = 9
_VK_MENU = 0x12
_KEY_UP = 2
_GW_OWNER = 4


def _same_program(path: str, wanted: str) -> bool:
    """Full paths compare whole; a bare "chrome.exe" compares by file name."""
    path, wanted = ntpath.normcase(path), ntpath.normcase(wanted)
    return path == wanted if ntpath.dirname(wanted) else ntpath.basename(path) == wanted


def _image_path(process_id: int) -> str | None:
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, process_id)
    if not handle:
        return None
    try:
        size = wintypes.DWORD(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return None
        return buffer.value
    finally:
        kernel32.CloseHandle(handle)


def find_window(executable_path: str) -> int | None:
    """A visible main window (not a tool or child window) of that program, or None."""
    user32 = ctypes.windll.user32
    found: list[int] = []

    def visit(hwnd: int, _: int) -> bool:
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, _GW_OWNER):
            return True
        if user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        process_id = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
        path = _image_path(process_id.value)
        if path and _same_program(path, executable_path):
            found.append(hwnd)
            return False
        return True

    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(visit)
    user32.EnumWindows(callback, 0)
    return found[0] if found else None


def window_title(executable_path: str) -> str:
    """The title of that program's main window ("" when it has none showing). Spotify's
    reads "Artist - Song" while it plays."""
    hwnd = find_window(executable_path)
    if hwnd is None:
        return ""
    user32 = ctypes.windll.user32
    title = ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(hwnd) + 1)
    user32.GetWindowTextW(hwnd, title, len(title))
    return title.value


def bring_to_front(hwnd: int) -> bool:
    """Windows lets only the foreground owner give focus away: attaching to its input for a
    moment makes the request honoured; the Alt tap is the last resort."""
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, _SW_RESTORE)
    foreground = user32.GetForegroundWindow()
    if foreground == hwnd:
        return True
    me = kernel32.GetCurrentThreadId()
    threads = {
        user32.GetWindowThreadProcessId(foreground, None),
        user32.GetWindowThreadProcessId(hwnd, None),
    } - {me}
    for thread in threads:
        user32.AttachThreadInput(me, thread, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        for thread in threads:
            user32.AttachThreadInput(me, thread, False)
    time.sleep(0.15)
    if user32.GetForegroundWindow() != hwnd:
        user32.keybd_event(_VK_MENU, 0, 0, 0)
        user32.keybd_event(_VK_MENU, 0, _KEY_UP, 0)
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.15)
    return bool(user32.GetForegroundWindow() == hwnd)


def focus_open_app(executable_path: str) -> bool:
    """True when a window of that program was brought to the front."""
    if sys.platform != "win32" or executable_path.lower().startswith("shell:"):
        return False  # a Store app id has no .exe to look for; it comes forward by itself
    try:
        hwnd = find_window(executable_path)
        return hwnd is not None and bring_to_front(hwnd)
    except OSError:
        logger.warning("could not look for an open %s", executable_path, exc_info=True)
        return False


class FocusFirstAppLauncher:
    """Brings an open copy to the front; launches only when none is open. With arguments
    (open the app on a folder) it always launches: the owner asked for something new."""

    def __init__(
        self, launcher: AppLauncher, focus: Callable[[str], bool] = focus_open_app
    ) -> None:
        self._launcher = launcher
        self._focus = focus

    def launch(self, executable_path: str, arguments: Sequence[str] = ()) -> None:
        if not arguments and self._focus(executable_path):
            logger.info("brought the open %s to the front", executable_path)
            return
        self._launcher.launch(executable_path, arguments)
