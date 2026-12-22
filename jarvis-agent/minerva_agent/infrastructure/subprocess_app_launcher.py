import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from minerva_agent.domain.errors import AppLaunchError

ProcessStarter = Callable[[list[str]], object]
SHELL_PREFIX = "shell:AppsFolder\\"
# Full path, so no other explorer.exe on PATH can be picked up.
EXPLORER = r"C:\Windows\explorer.exe"


class SubprocessAppLauncher:
    """Starts a program (.exe), or a Start menu app (shell:AppsFolder\\<AppID>) the way a
    click on the Start menu does: Store apps and Steam games included."""

    def __init__(self, process_starter: ProcessStarter = subprocess.Popen) -> None:
        self._process_starter = process_starter

    def launch(self, executable_path: str, arguments: Sequence[str] = ()) -> None:
        if executable_path.startswith(SHELL_PREFIX):
            command = [EXPLORER, executable_path]
        elif Path(executable_path).is_file():
            command = [executable_path, *arguments]
        else:
            raise AppLaunchError("executable was not found")

        try:
            self._process_starter(command)
        except OSError as error:
            raise AppLaunchError(str(error)) from error
