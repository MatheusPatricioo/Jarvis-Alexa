import subprocess
from collections.abc import Callable
from pathlib import Path

from jarvis_agent.domain.errors import AppLaunchError

ProcessStarter = Callable[[list[str]], object]


class SubprocessAppLauncher:
    def __init__(self, process_starter: ProcessStarter = subprocess.Popen) -> None:
        self._process_starter = process_starter

    def launch(self, executable_path: str) -> None:
        if not Path(executable_path).is_file():
            raise AppLaunchError("executable was not found")

        try:
            self._process_starter([executable_path])
        except OSError as error:
            raise AppLaunchError(str(error)) from error
