from jarvis_agent.application.ports import ScreenLocker
from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.errors import ScreenLockError


class LockComputerAction:
    name = "lock_computer"

    def __init__(self, screen_locker: ScreenLocker) -> None:
        self._screen_locker = screen_locker

    def execute(self, command: Command) -> ActionResult:
        try:
            self._screen_locker.lock()
        except ScreenLockError as error:
            return ActionResult.failed(f"could not lock the computer: {error}")
        return ActionResult.done("locked the computer")
