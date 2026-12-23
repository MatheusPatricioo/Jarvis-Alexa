import logging
from urllib.parse import urlparse

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.confirmation_gate import ConfirmationGate, Risk
from minerva_agent.application.ports import ActionPlanner
from minerva_agent.domain.action_plan import MAX_PLAN_STEPS, PlanDecision, PlannedStep
from minerva_agent.domain.action_result import STATUS_DONE, ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import GuardrailBlockedError, PlannerUnavailableError
from minerva_agent.domain.phrase import normalize_phrase

NO_MATCHING_ACTION_REPLY = "não sei fazer isso ainda"
PLANNER_UNAVAILABLE_REPLY = "a IA não respondeu agora, tenta de novo daqui a pouco"
GENERIC_HOST_PARTS = frozenset({"www", "m", "open", "com", "org", "net", "gov", "edu"})

logger = logging.getLogger(__name__)


class FreeTextAction:
    """Turns a free-text phrase into allowlisted actions: one, or a few run in order that
    stop at the first one that fails.

    The planner only proposes. The registry it hands the proposal to holds the
    allowlist and each action validates its own parameters before running.
    """

    name = "free_text"

    def __init__(
        self,
        action_planner: ActionPlanner,
        allowed_actions: ActionRegistry,
        gate: ConfirmationGate | None = None,
    ) -> None:
        self._action_planner = action_planner
        self._allowed_actions = allowed_actions
        self._gate = gate

    def execute(self, command: Command) -> ActionResult:
        if not command.text or not command.text.strip():
            return ActionResult.failed("field 'text' is required for free_text")

        try:
            plan = self._action_planner.plan(command.text)
        except PlannerUnavailableError:
            logger.warning("planner unavailable for %r", command.text, exc_info=True)
            return ActionResult.failed(PLANNER_UNAVAILABLE_REPLY)
        except GuardrailBlockedError as blocked:
            return ActionResult.blocked(blocked.reply)
        if plan.decision is not PlanDecision.RUN_ACTION or plan.action is None:
            return ActionResult.failed(NO_MATCHING_ACTION_REPLY)
        steps = plan.steps or (PlannedStep(plan.action, plan.target),)
        if len(steps) > MAX_PLAN_STEPS:
            return ActionResult.failed(
                f"são {len(steps)} passos; faço no máximo {MAX_PLAN_STEPS} de uma vez"
            )

        for step in steps:
            if not self._site_allowed(step.action, step.target, command.text):
                return ActionResult.failed(f"não abri {step.target}: você não citou esse site")

        results: list[ActionResult] = []
        for number, step in enumerate(steps, start=1):
            result = self._allowed_actions.execute(
                Command(action=step.action, target=step.target, request_id=command.request_id)
            )
            if result.status != STATUS_DONE and len(steps) > 1:
                return ActionResult.failed(
                    f"o passo {number} de {len(steps)} ({step.action}) falhou, "
                    f"parei ali: {result.detail}"
                )
            results.append(result)
        if len(results) == 1:
            return results[0]
        shown = [result.detail for result in results if result.shown]
        if shown:
            return ActionResult.reply(" ".join(shown))
        return ActionResult.done("; ".join(result.detail for result in results))

    def _site_allowed(self, action: str, target: str | None, said: str) -> bool:
        """A site the AI chose that the owner never named needs his yes."""
        if action != "open_url" or not target:
            return True
        host = (urlparse(target).hostname or "").removeprefix("www.")
        spoken = normalize_phrase(said).replace(" ", "")
        names = [part for part in host.split(".")[:-1] if part not in GENERIC_HOST_PARTS]
        if any(len(name) > 1 and name in spoken for name in names):
            return True
        if self._gate is None:
            return False
        return self._gate.allows(Risk.OUTBOUND, f"abrir o site {host}, que você não citou?")
