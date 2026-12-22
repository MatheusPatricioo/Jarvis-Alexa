import unittest

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.actions.run_routine import RunRoutineAction
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.routine_step import RoutineStep
from tests.fakes import FixedResultAction

WORK_SETUP_STEPS = [RoutineStep("open_app", "vscode"), RoutineStep("open_app", "chrome")]


class RunRoutineActionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.open_app = FixedResultAction("open_app", ActionResult.done("opened"))
        self.routine = RunRoutineAction(
            "start_work_setup", WORK_SETUP_STEPS, ActionRegistry([self.open_app])
        )

    def test_runs_every_step_in_order(self) -> None:
        self.routine.execute(Command(action="start_work_setup", request_id="req-1"))

        self.assertEqual(
            [
                Command("open_app", "vscode", "req-1"),
                Command("open_app", "chrome", "req-1"),
            ],
            self.open_app.received_commands,
        )

    def test_is_done_when_every_step_is_done(self) -> None:
        result = self.routine.execute(Command(action="start_work_setup"))

        self.assertEqual(ActionResult.done("ran routine 'start_work_setup' (2 steps)"), result)


class RunRoutineActionWithFailingStepTest(unittest.TestCase):
    def setUp(self) -> None:
        self.open_app = FixedResultAction("open_app", ActionResult.done("opened"))
        steps = [RoutineStep("run_shell", "format c:"), RoutineStep("open_app", "vscode")]
        self.routine = RunRoutineAction("arrived_home", steps, ActionRegistry([self.open_app]))

    def test_keeps_running_the_steps_after_a_failure(self) -> None:
        self.routine.execute(Command(action="arrived_home"))

        self.assertEqual([Command("open_app", "vscode")], self.open_app.received_commands)

    def test_reports_which_step_failed(self) -> None:
        result = self.routine.execute(Command(action="arrived_home"))

        self.assertEqual(
            ActionResult.failed(
                "1 of 2 steps failed: run_shell format c:: action 'run_shell' is not allowed"
            ),
            result,
        )
