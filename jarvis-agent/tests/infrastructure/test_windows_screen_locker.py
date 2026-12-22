import unittest

from minerva_agent.domain.errors import ScreenLockError
from minerva_agent.infrastructure.windows_screen_locker import (
    LOCK_WORKSTATION_COMMAND,
    WindowsScreenLocker,
)


class RecordingProcessStarter:
    def __init__(self) -> None:
        self.started_commands: list[list[str]] = []

    def __call__(self, command_line: list[str]) -> None:
        self.started_commands.append(command_line)


def refuse_to_start(command_line: list[str]) -> None:
    raise OSError("access denied")


class WindowsScreenLockerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.process_starter = RecordingProcessStarter()
        self.screen_locker = WindowsScreenLocker(self.process_starter)

    def test_runs_lock_workstation(self) -> None:
        self.screen_locker.lock()

        self.assertEqual([LOCK_WORKSTATION_COMMAND], self.process_starter.started_commands)

    def test_fails_when_operating_system_refuses_to_start(self) -> None:
        screen_locker = WindowsScreenLocker(refuse_to_start)

        with self.assertRaisesRegex(ScreenLockError, "access denied"):
            screen_locker.lock()
