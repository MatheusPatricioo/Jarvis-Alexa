"""A visible terminal: Windows Terminal if installed, else PowerShell in its own window."""

import shutil
import subprocess
from collections.abc import Callable

CREATE_NEW_CONSOLE = 0x00000010
CREATE_NO_WINDOW = 0x08000000
POWERSHELL = "powershell.exe"

ProcessStarter = Callable[[list[str], int], object]
"""Starts the argument list with the given Windows creation flags."""


def _start(arguments: list[str], creation_flags: int) -> object:
    return subprocess.Popen(arguments, creationflags=creation_flags)  # noqa: S603  # list args, no shell


def _quoted(text: str) -> str:
    """A PowerShell single-quoted string literal."""
    return "'" + text.replace("'", "''") + "'"


def _elevated(arguments: list[str]) -> list[str]:
    # Start-Process -Verb RunAs is what shows the UAC prompt; the owner answers it.
    argument_list = ",".join(_quoted(argument) for argument in arguments)
    script = f"Start-Process {POWERSHELL} -Verb RunAs"
    if arguments:
        script += f" -ArgumentList {argument_list}"
    return [POWERSHELL, "-NoProfile", "-Command", script]


class WindowsTerminal:
    def __init__(
        self,
        start: ProcessStarter = _start,
        find_program: Callable[[str], str | None] = shutil.which,
    ) -> None:
        self._start = start
        self._find_program = find_program

    def open(self, elevated: bool) -> None:
        if elevated:
            self._start(_elevated([]), CREATE_NO_WINDOW)
        else:
            self._start([self._find_program("wt.exe") or POWERSHELL], CREATE_NEW_CONSOLE)

    def run(self, command: str, elevated: bool) -> None:
        arguments = ["-NoExit", "-Command", command]
        if elevated:
            self._start(_elevated(arguments), CREATE_NO_WINDOW)
        else:
            self._start([POWERSHELL, *arguments], CREATE_NEW_CONSOLE)
