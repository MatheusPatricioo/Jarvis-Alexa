from collections.abc import Sequence

from minerva_agent.domain.action_plan import ActionPlan
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.domain.command import Command
from minerva_agent.domain.command_outcome import CommandOutcome
from minerva_agent.domain.errors import (
    AppLaunchError,
    InvalidCommandError,
    PlannerUnavailableError,
    ProjectAlreadyExistsError,
    ScreenLockError,
    UrlOpenError,
)


class FixedResultAction:
    def __init__(self, name: str, result: ActionResult) -> None:
        self.name = name
        self._result = result
        self.received_commands: list[Command] = []

    def execute(self, command: Command) -> ActionResult:
        self.received_commands.append(command)
        return self._result


class StubCommandParser:
    def __init__(self, command: Command) -> None:
        self._command = command

    def parse(self, payload: bytes) -> Command:
        return self._command


class RejectingCommandParser:
    def parse(self, payload: bytes) -> Command:
        raise InvalidCommandError("payload is not valid JSON")


class RecordingOutcomeListener:
    def __init__(self) -> None:
        self.outcomes: list[CommandOutcome] = []

    def on_outcome(self, outcome: CommandOutcome) -> None:
        self.outcomes.append(outcome)


class RecordingAppLauncher:
    def __init__(self) -> None:
        self.launched_paths: list[str] = []
        self.launched_arguments: list[list[str]] = []

    def launch(self, executable_path: str, arguments: Sequence[str] = ()) -> None:
        self.launched_paths.append(executable_path)
        self.launched_arguments.append(list(arguments))


class FailingAppLauncher:
    def launch(self, executable_path: str, arguments: Sequence[str] = ()) -> None:
        raise AppLaunchError("executable was not found")


class DictionaryAppCatalog:
    def __init__(self, app_paths: dict[str, str]) -> None:
        self._app_paths = app_paths

    def find_executable(self, app_name: str) -> str | None:
        return self._app_paths.get(app_name)

    def find_program(self, app_name: str) -> str | None:
        path = self._app_paths.get(app_name)
        return path if path and path.endswith(".exe") else None


class RecordingUrlOpener:
    def __init__(self) -> None:
        self.opened_urls: list[str] = []

    def open(self, url: str) -> None:
        self.opened_urls.append(url)


class FailingUrlOpener:
    def open(self, url: str) -> None:
        raise UrlOpenError("no browser accepted the URL")


class RecordingProjectWorkspace:
    def __init__(self) -> None:
        self.created_projects: list[str] = []

    def create(self, project_name: str) -> str:
        self.created_projects.append(project_name)
        return f"D:/dev/jarvis-projects/{project_name}"


class FullProjectWorkspace:
    def create(self, project_name: str) -> str:
        raise ProjectAlreadyExistsError(project_name)


class FixedPlanner:
    def __init__(self, plan: ActionPlan) -> None:
        self._plan = plan
        self.received_texts: list[str] = []

    def plan(self, text: str) -> ActionPlan:
        self.received_texts.append(text)
        return self._plan


class UnavailablePlanner:
    def plan(self, text: str) -> ActionPlan:
        raise PlannerUnavailableError("API is down")


class RecordingScreenLocker:
    def __init__(self) -> None:
        self.lock_count = 0

    def lock(self) -> None:
        self.lock_count += 1


class FailingScreenLocker:
    def lock(self) -> None:
        raise ScreenLockError("session is not interactive")


class RecordingAvatar:
    def __init__(self) -> None:
        self.states: list[AvatarState] = []
        self.heard_texts: list[str] = []
        self.actions: list[str] = []

    def show(self, state: AvatarState) -> None:
        self.states.append(state)

    def heard(self, text: str) -> None:
        self.heard_texts.append(text)

    def doing(self, action: str) -> None:
        self.states.append(AvatarState.EXECUTING)
        self.actions.append(action)


class ScriptedModel:
    """A TextModel that gives `reply`, or fails when `reply` is None."""

    def __init__(self, name: str, reply: str | None) -> None:
        self.name = name
        self.reply = reply
        self.prompts: list[tuple[str, str]] = []

    def complete(self, system: str, prompt: str) -> str:
        self.prompts.append((system, prompt))
        if self.reply is None:
            raise PlannerUnavailableError(f"{self.name} is down")
        return self.reply
