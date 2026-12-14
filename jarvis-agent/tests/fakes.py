from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.command_outcome import CommandOutcome
from jarvis_agent.domain.errors import AppLaunchError, InvalidCommandError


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

    def launch(self, executable_path: str) -> None:
        self.launched_paths.append(executable_path)


class FailingAppLauncher:
    def launch(self, executable_path: str) -> None:
        raise AppLaunchError("executable was not found")


class DictionaryAppCatalog:
    def __init__(self, app_paths: dict[str, str]) -> None:
        self._app_paths = app_paths

    def find_executable(self, app_name: str) -> str | None:
        return self._app_paths.get(app_name)
