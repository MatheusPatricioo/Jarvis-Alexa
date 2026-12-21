from typing import Protocol

from jarvis_agent.domain.action_plan import ActionPlan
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


class UrlOpener(Protocol):
    def open(self, url: str) -> None:
        """Raises UrlOpenError when the URL cannot be opened."""


class ProjectWorkspace(Protocol):
    def create(self, project_name: str) -> str:
        """Creates the project folder and returns its path.

        Raises ProjectAlreadyExistsError when the folder already exists.
        """


class ScreenLocker(Protocol):
    def lock(self) -> None:
        """Raises ScreenLockError when the screen cannot be locked."""


class ActionPlanner(Protocol):
    def plan(self, text: str) -> ActionPlan:
        """Raises PlannerUnavailableError when the model cannot be reached."""
