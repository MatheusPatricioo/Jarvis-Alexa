import subprocess
from collections.abc import Callable

from minerva_agent.domain.errors import ScreenLockError

ProcessStarter = Callable[[list[str]], object]

# Full path, so no other rundll32.exe on PATH can be picked up.
LOCK_WORKSTATION_COMMAND = [r"C:\Windows\System32\rundll32.exe", "user32.dll,LockWorkStation"]


class WindowsScreenLocker:
    """Locks Windows the same way as Win+L."""

    def __init__(self, process_starter: ProcessStarter = subprocess.Popen) -> None:
        self._process_starter = process_starter

    def lock(self) -> None:
        try:
            self._process_starter(LOCK_WORKSTATION_COMMAND)
        except OSError as error:
            raise ScreenLockError(str(error)) from error
