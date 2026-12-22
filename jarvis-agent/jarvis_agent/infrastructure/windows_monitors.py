"""The monitors Windows knows about, and where the avatar goes on them."""

import ctypes
import re
import sys
from ctypes import wintypes
from dataclasses import dataclass

FOCUS_SIZE = (380, 440)
FOCUS_MARGIN = 24


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


@dataclass(frozen=True)
class Monitor:
    number: int
    """The N of \\\\.\\DISPLAYN, the number Windows shows in Settings > Display."""
    area: Rect
    work_area: Rect
    """The area without the taskbar."""
    primary: bool

    def to_json(self) -> dict[str, object]:
        return {
            "number": self.number,
            "width": self.area.width,
            "height": self.area.height,
            "primary": self.primary,
        }


def pick_monitor(monitors: list[Monitor], wanted: int) -> Monitor | None:
    """Monitor number `wanted`; when it is not connected, the primary one."""
    exact = next((monitor for monitor in monitors if monitor.number == wanted), None)
    primary = next((monitor for monitor in monitors if monitor.primary), None)
    return exact or primary or (monitors[0] if monitors else None)


def window_rect(monitor: Monitor, mode: str, corner: str = "bottom-right") -> Rect:
    """Cinema: the whole monitor, over the taskbar. Focus: a small card in one corner
    (bottom-right, bottom-left, top-right or top-left), clear of the taskbar."""
    if mode != "focus":
        return monitor.area
    width, height = FOCUS_SIZE
    work = monitor.work_area
    left = (
        work.left + FOCUS_MARGIN if corner.endswith("left") else work.right - FOCUS_MARGIN - width
    )
    top = (
        work.top + FOCUS_MARGIN if corner.startswith("top") else work.bottom - FOCUS_MARGIN - height
    )
    return Rect(left, top, left + width, top + height)


class _MonitorInfo(ctypes.Structure):
    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    )


MONITORINFOF_PRIMARY = 1


def list_monitors() -> list[Monitor]:
    if sys.platform != "win32":
        return []
    user32 = ctypes.windll.user32
    monitors: list[Monitor] = []

    def collect(handle: int, _dc: int, _rect: object, _data: int) -> bool:
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(_MonitorInfo)
        if user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            match = re.search(r"(\d+)$", info.szDevice)
            area, work = info.rcMonitor, info.rcWork
            monitors.append(
                Monitor(
                    number=int(match[1]) if match else len(monitors) + 1,
                    area=Rect(area.left, area.top, area.right, area.bottom),
                    work_area=Rect(work.left, work.top, work.right, work.bottom),
                    primary=bool(info.dwFlags & MONITORINFOF_PRIMARY),
                )
            )
        return True

    callback_type = ctypes.WINFUNCTYPE(
        ctypes.c_bool, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), ctypes.c_long
    )
    user32.EnumDisplayMonitors(None, None, callback_type(collect), 0)
    return sorted(monitors, key=lambda monitor: monitor.number)


def make_dpi_aware() -> None:
    """Real pixels for monitor sizes and window positions, whatever the scaling."""
    if sys.platform == "win32":
        per_monitor_v2 = ctypes.c_void_p(-4)
        ctypes.windll.user32.SetProcessDpiAwarenessContext(per_monitor_v2)
