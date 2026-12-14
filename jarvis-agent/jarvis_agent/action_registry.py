from typing import Callable

from jarvis_agent.action_result import ActionResult
from jarvis_agent.command import Command

ActionHandler = Callable[[Command], ActionResult]


class ActionRegistry:
    """The allowlist: only actions registered here can ever run."""

    def __init__(self) -> None:
        self._handlers: dict[str, ActionHandler] = {}

    def register(self, action_name: str, handler: ActionHandler) -> None:
        self._handlers[action_name] = handler

    def execute(self, command: Command) -> ActionResult:
        handler = self._handlers.get(command.action)
        if handler is None:
            return ActionResult.failed(f"action '{command.action}' is not allowed")
        return handler(command)
