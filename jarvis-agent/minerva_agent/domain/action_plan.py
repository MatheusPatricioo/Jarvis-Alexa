from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

MAX_PLAN_STEPS = 5
"""A longer chain is more likely a misheard phrase than a real request."""


class PlanDecision(Enum):
    RUN_ACTION = "run_action"
    NO_MATCHING_ACTION = "no_matching_action"


@dataclass(frozen=True)
class PlannedStep:
    action: str
    target: str | None


@dataclass(frozen=True)
class ActionPlan:
    """What a planner decided to do with a free-text phrase."""

    decision: PlanDecision
    action: str | None = None
    target: str | None = None
    steps: tuple[PlannedStep, ...] = ()
    """Every action to run, in order; the first one is also `action` and `target`."""

    @classmethod
    def run(cls, action: str, target: str | None) -> "ActionPlan":
        return cls.run_steps([PlannedStep(action, target)])

    @classmethod
    def run_steps(cls, steps: Sequence[PlannedStep]) -> "ActionPlan":
        """Raises ValueError for an empty list."""
        if not steps:
            raise ValueError("a plan needs at least one step")
        return cls(PlanDecision.RUN_ACTION, steps[0].action, steps[0].target, tuple(steps))

    @classmethod
    def no_matching_action(cls) -> "ActionPlan":
        return cls(PlanDecision.NO_MATCHING_ACTION)
