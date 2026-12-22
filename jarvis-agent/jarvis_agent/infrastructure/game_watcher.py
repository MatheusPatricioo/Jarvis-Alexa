"""Notices when a game opens or closes, so the local model can give the GPU back.

Two signals, either is enough: a known game process (cs2.exe runs borderless, which
Windows does not report as full screen) or an exclusive full-screen Direct3D app.
"""

import ctypes
import logging
import sys
import threading
import time
from collections.abc import Callable, Collection
from ctypes import wintypes

logger = logging.getLogger(__name__)

DEFAULT_GAME_PROCESSES = frozenset({"cs2.exe"})
CHECK_EVERY_S = 5.0

_SNAPSHOT_PROCESSES = 0x2
_QUNS_RUNNING_D3D_FULL_SCREEN = 3
_INVALID_HANDLE = wintypes.HANDLE(-1).value


class _ProcessEntry(ctypes.Structure):
    _fields_ = [  # ctypes layout of PROCESSENTRY32W
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


def running_process_names() -> set[str]:
    """Lower-case exe names of every running process (Windows only; empty elsewhere)."""
    if sys.platform != "win32":
        return set()
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = kernel32.CreateToolhelp32Snapshot(_SNAPSHOT_PROCESSES, 0)
    if snapshot == _INVALID_HANDLE:
        return set()
    names: set[str] = set()
    entry = _ProcessEntry()
    entry.dwSize = ctypes.sizeof(_ProcessEntry)
    try:
        found = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while found:
            names.add(entry.szExeFile.lower())
            found = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return names


def full_screen_direct3d() -> bool:
    if sys.platform != "win32":
        return False
    state = ctypes.c_int(0)
    if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
        return False
    return state.value == _QUNS_RUNNING_D3D_FULL_SCREEN


def game_detector(games: Collection[str]) -> Callable[[], bool]:
    wanted = {name.lower() for name in games}
    return lambda: bool(wanted & running_process_names()) or full_screen_direct3d()


class GameWatcher:
    """Calls on_start when a game opens and on_stop when it closes. The first check
    reports the current state either way, so the caller can warm up or let go at start."""

    def __init__(
        self,
        on_start: Callable[[], None],
        on_stop: Callable[[], None],
        is_gaming: Callable[[], bool],
        interval_s: float = CHECK_EVERY_S,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._on_start = on_start
        self._on_stop = on_stop
        self._is_gaming = is_gaming
        self._interval_s = interval_s
        self._sleep = sleep
        self._gaming: bool | None = None

    def check(self) -> None:
        try:
            gaming = self._is_gaming()
        except OSError:
            logger.warning("could not check for games", exc_info=True)
            return
        if gaming == self._gaming:
            return
        self._gaming = gaming
        logger.info("game %s", "opened: local model lets the GPU go" if gaming else "closed")
        (self._on_start if gaming else self._on_stop)()

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="game-watcher").start()

    def _run(self) -> None:
        while True:
            self.check()
            self._sleep(self._interval_s)
