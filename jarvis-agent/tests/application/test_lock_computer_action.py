import unittest

from minerva_agent.application.actions.lock_computer import LockComputerAction
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from tests.fakes import FailingScreenLocker, RecordingScreenLocker


class LockComputerActionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.screen_locker = RecordingScreenLocker()
        self.lock_computer = LockComputerAction(self.screen_locker)

    def test_locks_the_screen(self) -> None:
        result = self.lock_computer.execute(Command(action="lock_computer"))

        self.assertEqual(ActionResult.done("locked the computer"), result)
        self.assertEqual(1, self.screen_locker.lock_count)

    def test_reports_when_the_screen_cannot_be_locked(self) -> None:
        lock_computer = LockComputerAction(FailingScreenLocker())

        result = lock_computer.execute(Command(action="lock_computer"))

        self.assertEqual(
            ActionResult.failed("could not lock the computer: session is not interactive"),
            result,
        )
