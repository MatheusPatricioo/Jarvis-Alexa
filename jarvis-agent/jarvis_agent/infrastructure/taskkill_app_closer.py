import subprocess
from collections.abc import Callable
from pathlib import PureWindowsPath

from jarvis_agent.domain.errors import AppCloseError

# Full path, so no other taskkill.exe on PATH can be picked up.
TASKKILL = r"C:\Windows\System32\taskkill.exe"
NOT_RUNNING = 128

Runner = Callable[[list[str]], subprocess.CompletedProcess[bytes]]


def _run(arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
    # Fixed executable; the image name comes from apps.json, never from speech.
    return subprocess.run(arguments, capture_output=True, check=False)  # noqa: S603


class TaskkillAppCloser:
    """Without /F taskkill asks the windows to close (like their X); with /F it kills."""

    def __init__(self, runner: Runner = _run) -> None:
        self._runner = runner

    def close(self, executable_path: str, force: bool) -> None:
        arguments = [TASKKILL, "/IM", PureWindowsPath(executable_path).name]
        try:
            result = self._runner([*arguments, "/F"] if force else arguments)
        except OSError as error:
            raise AppCloseError(str(error)) from error
        if result.returncode == NOT_RUNNING:
            raise AppCloseError("ele não está aberto")
        if result.returncode != 0:
            message = result.stderr.decode("oem", errors="replace").strip()
            raise AppCloseError(message or f"taskkill terminou com código {result.returncode}")
