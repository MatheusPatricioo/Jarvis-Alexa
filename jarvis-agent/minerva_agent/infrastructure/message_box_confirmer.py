import ctypes
import sys

MB_YESNO = 0x04
MB_ICONWARNING = 0x30
MB_DEFBUTTON2 = 0x100  # "No" is the default: Enter alone never approves
MB_SETFOREGROUND = 0x10000
MB_TOPMOST = 0x40000
IDYES = 6


class MessageBoxConfirmer:
    """Asks with a Windows Yes/No box on top of every window."""

    def __init__(self, title: str = "Minerva piloto") -> None:
        self._title = title

    def confirm(self, question: str) -> bool:
        if sys.platform != "win32":
            return False
        flags = MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 | MB_SETFOREGROUND | MB_TOPMOST
        return bool(ctypes.windll.user32.MessageBoxW(None, question, self._title, flags) == IDYES)
