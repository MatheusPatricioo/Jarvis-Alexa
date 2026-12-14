from typing import Protocol

from jarvis_agent.domain.command import Command
from jarvis_agent.domain.command_outcome import CommandOutcome


class CommandParser(Protocol):
    def parse(self, payload: bytes) -> Command:
        """Raises InvalidCommandError when the payload is not a valid command."""


class AppCatalog(Protocol):
    def find_executable(self, app_name: str) -> str | None: ...


class AppLauncher(Protocol):
    def launch(self, executable_path: str) -> None:
        """Raises AppLaunchError when the app cannot be started."""


class CommandOutcomeListener(Protocol):
    """Observer: told about every outcome, whatever it was."""

    def on_outcome(self, outcome: CommandOutcome) -> None: ...
