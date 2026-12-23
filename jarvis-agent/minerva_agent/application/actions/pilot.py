import logging
import time
from collections.abc import Callable

from minerva_agent.application.actions.free_text import PLANNER_UNAVAILABLE_REPLY
from minerva_agent.application.ports import (
    Confirmer,
    DesktopController,
    PilotPlanner,
    ScreenReader,
    StopSwitch,
)
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import GuardrailBlockedError, PlannerUnavailableError
from minerva_agent.domain.pilot import PilotStep, PilotStepKind, Screen
from minerva_agent.domain.pilot_safety import confirmation_question, refusal

STOPPED_REPLY = "parei o piloto"
DECLINED_REPLY = "não fiz: você não autorizou"
MAX_WAIT_MS = 3000

logger = logging.getLogger(__name__)


class PilotAction:
    """Pilot mode: drives the mouse and keyboard on the active window until the request
    is done, one screen at a time.

    The planner sees the window and proposes steps; each risky step (payment, password,
    deleting) waits for the user's yes, and Esc or moving the mouse stops everything.
    """

    name = "pilot"

    def __init__(
        self,
        screen_reader: ScreenReader,
        desktop: DesktopController,
        planner: PilotPlanner,
        stop_switch: StopSwitch,
        confirmer: Confirmer,
        max_rounds: int = 8,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._screen_reader = screen_reader
        self._desktop = desktop
        self._planner = planner
        self._stop_switch = stop_switch
        self._confirmer = confirmer
        self._max_rounds = max_rounds
        self._sleep = sleep

    def execute(self, command: Command) -> ActionResult:
        request = (command.text or "").strip()
        if not request:
            return ActionResult.failed("diga o que o piloto deve fazer")
        self._stop_switch.start()
        try:
            return self._drive(request)
        finally:
            self._stop_switch.end()

    def _drive(self, request: str) -> ActionResult:
        done: list[str] = []
        for _ in range(self._max_rounds):
            screen = self._screen_reader.read()
            try:
                steps = self._planner.next_steps(request, screen, done)
            except PlannerUnavailableError:
                logger.warning("pilot planner unavailable for %r", request, exc_info=True)
                return ActionResult.failed(PLANNER_UNAVAILABLE_REPLY)
            except GuardrailBlockedError as blocked:
                return ActionResult.blocked(blocked.reply)
            if not steps:
                return ActionResult.failed("o piloto não soube o que fazer nesta tela")
            for step in steps:
                if self._stop_switch.stop_requested():
                    return ActionResult.failed(STOPPED_REPLY)
                if step.kind is PilotStepKind.DONE:
                    return ActionResult.done(step.text or "pronto")
                if (refused := refusal(step, screen)) is not None:
                    return ActionResult.failed(refused)
                question = confirmation_question(step, screen)
                if question is not None:
                    with self._stop_switch.paused():
                        allowed = self._confirmer.confirm(question)
                    if not allowed:
                        return ActionResult.failed(DECLINED_REPLY)
                done.append(self._run(step, screen))
            if self._stop_switch.stop_requested():
                return ActionResult.failed(STOPPED_REPLY)
        return ActionResult.failed(f"o piloto não terminou em {self._max_rounds} telas")

    def _run(self, step: PilotStep, screen: Screen) -> str:
        """Does one step and says what was done, for the planner's next turn."""
        control = screen.control(step.control)
        with self._stop_switch.paused():
            if step.kind is PilotStepKind.CLICK and control:
                self._desktop.click(control)
                return f"clicked #{control.number} {control.name!r}"
            if step.kind is PilotStepKind.TYPE and control:
                self._desktop.type_text(control, step.text)
                return f"typed into #{control.number} {control.name!r}"
            if step.kind is PilotStepKind.PRESS:
                try:
                    self._desktop.press(step.text)
                except ValueError:
                    return f"unknown keys {step.text!r}, nothing pressed"
                return f"pressed {step.text}"
            if step.kind is PilotStepKind.SCROLL:
                self._desktop.scroll(down=step.text != "up")
                return f"scrolled {step.text or 'down'}"
        if step.kind is PilotStepKind.WAIT:
            self._sleep(min(int(step.text or 0), MAX_WAIT_MS) / 1000)
            return f"waited {step.text} ms"
        if step.kind is PilotStepKind.SAY:
            logger.info("pilot says: %s", step.text)
            return f"said {step.text!r}"
        return f"skipped {step.kind} on a control that is not on screen"
