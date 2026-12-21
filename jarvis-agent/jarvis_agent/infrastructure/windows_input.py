"""Real keyboard input on Windows through SendInput, with no extra library."""

import ctypes
import sys
from ctypes import wintypes

MODIFIERS = {"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B}
NAMED_KEYS = {
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "space": 0x20, "home": 0x24,
    "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28,
    "left": 0x25, "right": 0x27, "insert": 0x2D,
    **{f"f{n}": 0x6F + n for n in range(1, 13)},
}  # fmt: skip


def parse_keys(keys: str) -> list[int]:
    """ "ctrl+shift+t" -> virtual-key codes, modifiers first. Raises ValueError if unknown."""
    names = [name.strip().lower() for name in keys.split("+") if name.strip()]
    if not names:
        raise ValueError("no keys")
    codes: list[int] = []
    for name in names:
        if name in MODIFIERS:
            codes.append(MODIFIERS[name])
        elif name in NAMED_KEYS:
            codes.append(NAMED_KEYS[name])
        elif len(name) == 1 and name.isascii() and name.isalnum():
            codes.append(ord(name.upper()))
        else:
            raise ValueError(f"unknown key {name!r}")
    return codes


KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD = 1


class _KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MouseInput(ctypes.Structure):  # only here so the union has Windows' real size
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [("ki", _KeyboardInput), ("mi", _MouseInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _InputUnion)]


def _key_event(vk: int, scan: int, flags: int) -> _Input:
    return _Input(INPUT_KEYBOARD, _InputUnion(ki=_KeyboardInput(vk, scan, flags, 0, 0)))


def _send(events: list[_Input]) -> None:
    if sys.platform != "win32":
        raise OSError("keyboard input only works on Windows")
    array = (_Input * len(events))(*events)
    sent = ctypes.windll.user32.SendInput(len(events), array, ctypes.sizeof(_Input))
    if sent != len(events):
        raise OSError("Windows refused the key presses")


def press_keys(keys: str) -> None:
    codes = parse_keys(keys)
    downs = [_key_event(code, 0, 0) for code in codes]
    ups = [_key_event(code, 0, KEYEVENTF_KEYUP) for code in reversed(codes)]
    _send(downs + ups)


def type_unicode(text: str) -> None:
    """Types any text as characters, so braces, accents and emoji come out as written."""
    units = text.encode("utf-16-le")
    events: list[_Input] = []
    for index in range(0, len(units), 2):
        unit = int.from_bytes(units[index : index + 2], "little")
        events.append(_key_event(0, unit, KEYEVENTF_UNICODE))
        events.append(_key_event(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    if events:
        _send(events)
