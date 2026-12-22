import ctypes
import logging
import sys
import threading
from collections.abc import Callable
from ctypes import wintypes

from minerva_agent.infrastructure.windows_input import MODIFIERS, parse_keys

logger = logging.getLogger(__name__)

HOTKEY_MODIFIERS = {0x11: 0x0002, 0x12: 0x0001, 0x10: 0x0004, 0x5B: 0x0008}  # ctrl alt shift win
MOD_NOREPEAT = 0x4000  # holding the keys fires once
WM_HOTKEY = 0x0312
HOTKEY_ID = 1


def parse_hotkey(combo: str) -> tuple[int, int]:
    """ "ctrl+alt+j" -> (RegisterHotKey modifiers, virtual key). Raises ValueError.

    Needs at least one modifier and exactly one other key, so typing can never fire it.
    """
    codes = parse_keys(combo)
    modifier_codes = set(MODIFIERS.values())
    keys = [code for code in codes if code not in modifier_codes]
    modifiers = [code for code in codes if code in modifier_codes]
    if len(keys) != 1 or not modifiers:
        raise ValueError(f"hotkey {combo!r} needs modifiers plus one key, e.g. ctrl+alt+j")
    flags = MOD_NOREPEAT
    for code in modifiers:
        flags |= HOTKEY_MODIFIERS[code]
    return flags, keys[0]


class GlobalHotkey:
    """Calls `on_press` whenever the key combo is pressed, whatever app is in front."""

    def __init__(self, combo: str, on_press: Callable[[], None]) -> None:
        self._combo = combo
        self._modifiers, self._key = parse_hotkey(combo)
        self._on_press = on_press

    def start(self) -> None:
        if sys.platform != "win32":
            logger.warning("the activation hotkey only works on Windows")
            return
        threading.Thread(target=self._listen, daemon=True, name="minerva-hotkey").start()

    def _listen(self) -> None:
        # Windows posts WM_HOTKEY to the thread that registered it, so both happen here.
        user32 = ctypes.windll.user32
        if not user32.RegisterHotKey(None, HOTKEY_ID, self._modifiers, self._key):
            logger.warning("%s is taken by another app; the activation hotkey is off", self._combo)
            return
        logger.info("press %s to talk to Minerva without the wake word", self._combo)
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY and message.wParam == HOTKEY_ID:
                try:
                    self._on_press()
                except Exception:
                    logger.exception("the activation hotkey failed")
