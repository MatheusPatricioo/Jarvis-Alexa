from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.ports import CommandOutcomeListener, CommandParser
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command_outcome import CommandOutcome
from minerva_agent.domain.errors import InvalidCommandError


class ProcessCommandUseCase:
    """Raw payload in, outcome out. Listeners hear about every outcome."""

    def __init__(
        self,
        command_parser: CommandParser,
        action_registry: ActionRegistry,
        listeners: list[CommandOutcomeListener],
    ) -> None:
        self._command_parser = command_parser
        self._action_registry = action_registry
        self._listeners = listeners

    def execute(self, payload: bytes) -> CommandOutcome:
        outcome = self._build_outcome(payload)
        for listener in self._listeners:
            listener.on_outcome(outcome)
        return outcome

    def _build_outcome(self, payload: bytes) -> CommandOutcome:
        try:
            command = self._command_parser.parse(payload)
        except InvalidCommandError as error:
            return CommandOutcome(
                request_id=None, action=None, result=ActionResult.failed(str(error))
            )

        result = self._action_registry.execute(command)
        return CommandOutcome(request_id=command.request_id, action=command.action, result=result)
