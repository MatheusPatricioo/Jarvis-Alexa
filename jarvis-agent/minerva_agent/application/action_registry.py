import logging

from minerva_agent.domain.action import Action
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.redaction import redact

# Every action that ran, with secrets hidden: the action log (actions.log next to the
# other logs, see configure_logging).
action_log = logging.getLogger("minerva_agent.actions")


class ActionRegistry:
    """The allowlist: only registered actions can ever run."""

    def __init__(self, actions: list[Action]) -> None:
        self._actions = {action.name: action for action in actions}

    def execute(self, command: Command) -> ActionResult:
        action = self._actions.get(command.action)
        if action is None:
            return ActionResult.failed(f"action '{command.action}' is not allowed")
        result = action.execute(command)
        action_log.info(
            "%s target=%r status=%s detail=%r",
            command.action,
            redact(command.target or "")[:200],
            result.status,
            redact(result.detail)[:200],
        )
        return result
