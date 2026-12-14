from jarvis_agent.application.ports import ActionPlanner
from jarvis_agent.domain.action_plan import ActionPlan, PlanDecision


class EscalatingActionPlanner:
    """Chain of responsibility: the fast, cheap planner answers first, and the
    stronger one is asked only when the fast one says the phrase is too complex."""

    def __init__(self, fast_planner: ActionPlanner, strong_planner: ActionPlanner) -> None:
        self._fast_planner = fast_planner
        self._strong_planner = strong_planner

    def plan(self, text: str) -> ActionPlan:
        fast_plan = self._fast_planner.plan(text)
        if fast_plan.decision is PlanDecision.NEEDS_STRONGER_MODEL:
            return self._strong_planner.plan(text)
        return fast_plan
