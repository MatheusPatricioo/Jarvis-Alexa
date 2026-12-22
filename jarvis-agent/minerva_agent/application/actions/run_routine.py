from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.domain.action_result import STATUS_DONE, ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.routine_step import RoutineStep


class RunRoutineAction:
    """Composite: one routine name runs several allowlisted steps in order.

    A failed step does not stop the others: a missing app should not keep the rest closed.
    The steps can only reach the actions in step_actions, so a routine never runs another
    routine or free text.
    """

    def __init__(self, name: str, steps: list[RoutineStep], step_actions: ActionRegistry) -> None:
        self.name = name
        self._steps = steps
        self._step_actions = step_actions

    def execute(self, command: Command) -> ActionResult:
        failures = [
            self._describe_failure(step, result)
            for step, result in self._run_steps(command.request_id)
            if result.status != STATUS_DONE
        ]
        if failures:
            return ActionResult.failed(
                f"{len(failures)} of {len(self._steps)} steps failed: {'; '.join(failures)}"
            )
        return ActionResult.done(f"ran routine '{self.name}' ({len(self._steps)} steps)")

    def _run_steps(self, request_id: str | None) -> list[tuple[RoutineStep, ActionResult]]:
        return [
            (step, self._step_actions.execute(Command(step.action, step.target, request_id)))
            for step in self._steps
        ]

    @staticmethod
    def _describe_failure(step: RoutineStep, result: ActionResult) -> str:
        return f"{step.action} {step.target or ''}".strip() + f": {result.detail}"
