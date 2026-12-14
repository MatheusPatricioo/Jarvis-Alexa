import subprocess
from pathlib import Path
from typing import Callable

from jarvis_agent.action_result import ActionResult
from jarvis_agent.command import Command

AppLauncher = Callable[[str], None]


def launch_with_subprocess(executable_path: str) -> None:
    subprocess.Popen([executable_path])


class OpenAppAction:
    def __init__(
        self,
        app_paths: dict[str, str],
        launcher: AppLauncher = launch_with_subprocess,
    ) -> None:
        self._app_paths = app_paths
        self._launcher = launcher

    def __call__(self, command: Command) -> ActionResult:
        if not command.target:
            return ActionResult.failed("field 'target' is required for open_app")

        executable_path = self._app_paths.get(command.target)
        if executable_path is None:
            return ActionResult.failed(f"app '{command.target}' is not in the allowlist")

        if not Path(executable_path).is_file():
            return ActionResult.failed(f"executable for '{command.target}' was not found")

        self._launcher(executable_path)
        return ActionResult.done(f"opened '{command.target}'")
