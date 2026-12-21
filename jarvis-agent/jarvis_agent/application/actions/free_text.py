import logging

from jarvis_agent.application.action_registry import ActionRegistry
from jarvis_agent.application.ports import ActionPlanner
from jarvis_agent.domain.action_plan import PlanDecision
from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.errors import PlannerUnavailableError

NO_MATCHING_ACTION_REPLY = "não sei fazer isso ainda"
PLANNER_UNAVAILABLE_REPLY = "o Claude não respondeu agora, tenta de novo daqui a pouco"

logger = logging.getLogger(__name__)


class FreeTextAction:
    """Turns a free-text phrase into one allowlisted action.

    The planner only proposes. The registry it hands the proposal to holds the
    allowlist and each action validates its own parameters before running.
    """

    name = "free_text"

    def __init__(self, action_planner: ActionPlanner, allowed_actions: ActionRegistry) -> None:
        self._action_planner = action_planner
        self._allowed_actions = allowed_actions

    def execute(self, command: Command) -> ActionResult:
        if not command.text or not command.text.strip():
            return ActionResult.failed("field 'text' is required for free_text")

        try:
            plan = self._action_planner.plan(command.text)
        except PlannerUnavailableError:
            logger.warning("planner unavailable for %r", command.text, exc_info=True)
            return ActionResult.failed(PLANNER_UNAVAILABLE_REPLY)
        if plan.decision is not PlanDecision.RUN_ACTION or plan.action is None:
            return ActionResult.failed(NO_MATCHING_ACTION_REPLY)

        return self._allowed_actions.execute(
            Command(action=plan.action, target=plan.target, request_id=command.request_id)
        )
