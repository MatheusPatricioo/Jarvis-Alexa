from dataclasses import dataclass
from enum import Enum


class PlanDecision(Enum):
    RUN_ACTION = "run_action"
    NO_MATCHING_ACTION = "no_matching_action"
    NEEDS_STRONGER_MODEL = "needs_stronger_model"


@dataclass(frozen=True)
class ActionPlan:
    """What a planner decided to do with a free-text phrase."""

    decision: PlanDecision
    action: str | None = None
    target: str | None = None

    @classmethod
    def run(cls, action: str, target: str | None) -> "ActionPlan":
        return cls(PlanDecision.RUN_ACTION, action, target)

    @classmethod
    def no_matching_action(cls) -> "ActionPlan":
        return cls(PlanDecision.NO_MATCHING_ACTION)

    @classmethod
    def needs_stronger_model(cls) -> "ActionPlan":
        return cls(PlanDecision.NEEDS_STRONGER_MODEL)
