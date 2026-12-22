from dataclasses import dataclass

from minerva_agent.domain.action_result import ActionResult


@dataclass(frozen=True)
class CommandOutcome:
    """What happened to one command: the event the PC sends back."""

    request_id: str | None
    action: str | None
    result: ActionResult
