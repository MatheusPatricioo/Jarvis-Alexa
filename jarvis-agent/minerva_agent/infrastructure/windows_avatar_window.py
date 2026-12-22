"""The avatar window: Edge (or Chrome) in app mode, then turned into a borderless window on
the chosen monitor, over the taskbar in cinema mode.

The browser gets its own profile folder on drive D, so nothing of it lands on C and its
windows are easy to tell apart from the owner's own browsing. Windows are found by their
page titles, which only the avatar pages use.
"""

import ctypes
import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from ctypes import wintypes
from pathlib import Path

from minerva_agent.infrastructure.windows_monitors import (
    Monitor,
    list_monitors,
    pick_monitor,
    window_rect,
)

logger = logging.getLogger(__name__)

AVATAR_TITLE = "Minerva Avatar"
STUDIO_TITLE = "Avatar Studio"
WINDOW_WAIT_S = 15.0
STUDIO_SIZE = (1440, 900)

GWL_STYLE = -16
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
SWP_FRAMECHANGED, SWP_SHOWWINDOW, SWP_NOACTIVATE = 0x0020, 0x0040, 0x0010
SW_HIDE, SW_SHOW, SW_RESTORE = 0, 5, 9
WM_CLOSE = 0x0010


def _user32() -> ctypes.WinDLL:
    """user32 with the pointer-sized signatures that 64-bit window calls need."""
    user32 = ctypes.windll.user32
    user32.SetWindowPos.argtypes = (
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.UINT,
    )  # fmt: skip
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int)
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
    for name in ("ShowWindow", "IsWindowVisible"):
        getattr(user32, name).argtypes = (wintypes.HWND, ctypes.c_int)[
            : 2 if name == "ShowWindow" else 1
        ]
    user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
    user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
    user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    return user32


def installed_browsers() -> list[Path]:
    """Edge first (it ships with Windows), then Chrome, in their usual install places."""
    roots = [os.environ.get(name, "") for name in ("PROGRAMFILES(X86)", "PROGRAMFILES")]
    local = os.environ.get("LOCALAPPDATA", "")
    return [
        *(Path(root, "Microsoft/Edge/Application/msedge.exe") for root in roots if root),
        *(Path(root, "Google/Chrome/Application/chrome.exe") for root in roots if root),
        *([Path(local, "Google/Chrome/Application/chrome.exe")] if local else []),
    ]


def browser_command(browser: Path, url: str, profile: Path, size: tuple[int, int]) -> list[str]:
    width, height = size
    return [
        str(browser),
        f"--app={url}",
        f"--user-data-dir={profile}",
        f"--window-size={width},{height}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        "--disable-features=Translate,msEdgeSidebarV2,msUndersideButton",
        "--autoplay-policy=no-user-gesture-required",
    ]


def find_window(title: str) -> int | None:
    """The top-level window with exactly this title (hidden ones too)."""
    if sys.platform != "win32":
        return None
    user32 = _user32()
    found: list[int] = []

    def check(handle: int, _data: int) -> bool:
        length = user32.GetWindowTextLengthW(handle)
        if length == len(title):
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(handle, buffer, length + 1)
            if buffer.value == title:
                found.append(handle)
                return False
        return True

    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows(callback_type(check), 0)
    return found[0] if found else None


class WindowsAvatarWindow:
    """show / hide / apply for the avatar, open for the Studio. Thread-safe: the tray,
    the hotkey and the page (Esc) all call it."""

    def __init__(
        self,
        url: str,
        studio_url: str,
        profile: Path,
        default_monitor: int,
        active_screen: Callable[[], Mapping[str, object]],
        browsers: Sequence[Path] | None = None,
        monitors: Callable[[], list[Monitor]] = list_monitors,
        launch: Callable[[list[str]], object] = subprocess.Popen,
    ) -> None:
        self._url = url
        self._studio_url = studio_url
        self._profile = profile
        self._default_monitor = default_monitor
        self._active_screen = active_screen
        self._browsers = installed_browsers() if browsers is None else browsers
        self._monitors = monitors
        self._launch = launch
        self._lock = threading.Lock()

    def show(self) -> None:
        with self._lock:
            handle = find_window(AVATAR_TITLE) or self._open(self._url, AVATAR_TITLE)
            if handle:
                self._place(handle, self._active_screen(), activate=True)

    def hide(self) -> None:
        with self._lock:
            handle = find_window(AVATAR_TITLE)
            if handle:
                _user32().ShowWindow(handle, SW_HIDE)

    def apply(self, screen: Mapping[str, object]) -> None:
        with self._lock:
            handle = find_window(AVATAR_TITLE)
            if handle and _user32().IsWindowVisible(handle):
                self._place(handle, screen, activate=False)

    def open_studio(self) -> None:
        with self._lock:
            handle = find_window(STUDIO_TITLE)
            if handle:
                user32 = _user32()
                user32.ShowWindow(handle, SW_RESTORE)
                user32.SetForegroundWindow(handle)
                return
            self._open(self._studio_url, STUDIO_TITLE, STUDIO_SIZE)

    def close_all(self) -> None:
        """Minerva is quitting: its windows go with it."""
        for title in (AVATAR_TITLE, STUDIO_TITLE):
            handle = find_window(title)
            if handle:
                _user32().PostMessageW(handle, WM_CLOSE, 0, 0)

    def _open(self, url: str, title: str, size: tuple[int, int] = (640, 640)) -> int | None:
        browser = next((path for path in self._browsers if path.is_file()), None)
        if browser is None:
            logger.warning("no Edge or Chrome found; open %s by hand", url)
            return None
        self._profile.mkdir(parents=True, exist_ok=True)
        self._launch(browser_command(browser, url, self._profile, size))
        deadline = time.monotonic() + WINDOW_WAIT_S
        while time.monotonic() < deadline:
            handle = find_window(title)
            if handle:
                return handle
            time.sleep(0.2)
        logger.warning("the %s window did not appear", title)
        return None

    def _place(self, handle: int, screen: Mapping[str, object], activate: bool) -> None:
        wanted = screen.get("monitor")
        number = wanted if isinstance(wanted, int) and wanted > 0 else self._default_monitor
        monitor = pick_monitor(self._monitors(), number)
        if monitor is None:
            return
        rect = window_rect(
            monitor, str(screen.get("mode", "cinema")), str(screen.get("corner", "bottom-right"))
        )
        user32 = _user32()
        style = user32.GetWindowLongPtrW(handle, GWL_STYLE) & 0xFFFFFFFF
        frame = WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
        user32.SetWindowLongPtrW(handle, GWL_STYLE, (style & ~frame) | WS_POPUP)
        on_top = HWND_TOPMOST if screen.get("alwaysOnTop", True) else HWND_NOTOPMOST
        flags = SWP_FRAMECHANGED | SWP_SHOWWINDOW | (0 if activate else SWP_NOACTIVATE)
        user32.SetWindowPos(handle, on_top, rect.left, rect.top, rect.width, rect.height, flags)
        if activate:
            user32.ShowWindow(handle, SW_SHOW)
            user32.SetForegroundWindow(handle)
