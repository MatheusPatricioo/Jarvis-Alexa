import subprocess
from collections.abc import Callable
from pathlib import PureWindowsPath

from minerva_agent.domain.errors import AppCloseError
from minerva_agent.infrastructure.installed_apps import program_path
from minerva_agent.infrastructure.subprocess_app_launcher import SHELL_PREFIX

# Full path, so no other taskkill.exe on PATH can be picked up.
TASKKILL = r"C:\Windows\System32\taskkill.exe"
NOT_RUNNING = 128

Runner = Callable[[list[str]], subprocess.CompletedProcess[bytes]]


def _run(arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
    # Fixed executable; the image name comes from apps.json, never from speech.
    # No window: Minerva has no console, so taskkill would flash one up and take the focus.
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(arguments, capture_output=True, check=False, creationflags=no_window)  # noqa: S603


def image_name(executable_path: str) -> str:
    """The process name to close: "chrome.exe", also for a Start menu app."""
    if not executable_path.startswith(SHELL_PREFIX):
        return PureWindowsPath(executable_path).name
    app_id = executable_path.removeprefix(SHELL_PREFIX)
    if program := program_path(app_id):
        return PureWindowsPath(program).name
    if "!" in app_id:
        # shortcut: a Store app's process is usually named after its entry point
        # (...!Spotify -> Spotify.exe); one that is not needs a line in apps.json.
        return app_id.rsplit("!", 1)[1] + ".exe"
    raise AppCloseError("não sei o nome do processo dele; ponha o .exe no apps.json")


class TaskkillAppCloser:
    """Without /F taskkill asks the windows to close (like their X); with /F it kills."""

    def __init__(self, runner: Runner = _run) -> None:
        self._runner = runner

    def close(self, executable_path: str, force: bool) -> None:
        arguments = [TASKKILL, "/IM", image_name(executable_path)]
        try:
            result = self._runner([*arguments, "/F"] if force else arguments)
        except OSError as error:
            raise AppCloseError(str(error)) from error
        if result.returncode == NOT_RUNNING:
            raise AppCloseError("ele não está aberto")
        if result.returncode != 0:
            message = result.stderr.decode("oem", errors="replace").strip()
            raise AppCloseError(message or f"taskkill terminou com código {result.returncode}")
