from typing import Protocol

from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command


class Action(Protocol):
    """Strategy: one class per thing the PC knows how to do."""

    name: str

    def execute(self, command: Command) -> ActionResult: ...
