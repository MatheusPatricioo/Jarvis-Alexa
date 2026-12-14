from jarvis_agent.domain.action import Action
from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command


class ActionRegistry:
    """The allowlist: only registered actions can ever run."""

    def __init__(self, actions: list[Action]) -> None:
        self._actions = {action.name: action for action in actions}

    def execute(self, command: Command) -> ActionResult:
        action = self._actions.get(command.action)
        if action is None:
            return ActionResult.failed(f"action '{command.action}' is not allowed")
        return action.execute(command)
