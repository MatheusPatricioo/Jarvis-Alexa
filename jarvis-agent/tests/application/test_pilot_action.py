import unittest
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from minerva_agent.application.actions.free_text import PLANNER_UNAVAILABLE_REPLY
from minerva_agent.application.actions.pilot import DECLINED_REPLY, STOPPED_REPLY, PilotAction
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import PlannerUnavailableError
from minerva_agent.domain.pilot import PilotStep, PilotStepKind, Screen, ScreenControl

SCREEN = Screen(
    "Bloco de Notas",
    (ScreenControl(1, "Editor de texto", "Document"), ScreenControl(2, "Excluir", "Button")),
)
CLICK, TYPE, PRESS, DONE = (
    PilotStepKind.CLICK,
    PilotStepKind.TYPE,
    PilotStepKind.PRESS,
    PilotStepKind.DONE,
)


class FixedScreen:
    def read(self) -> Screen:
        return SCREEN


class RecordingDesktop:
    def __init__(self) -> None:
        self.actions: list[str] = []

    def click(self, control: ScreenControl) -> None:
        self.actions.append(f"click {control.number}")

    def type_text(self, control: ScreenControl, text: str) -> None:
        self.actions.append(f"type {control.number} {text}")

    def press(self, keys: str) -> None:
        self.actions.append(f"press {keys}")

    def scroll(self, down: bool) -> None:
        self.actions.append("scroll")


class ScriptedPlanner:
    """One list of steps per screen; None fails like an API outage."""

    def __init__(self, rounds: list[list[PilotStep] | None]) -> None:
        self._rounds = iter(rounds)
        self.done_seen: list[list[str]] = []

    def next_steps(self, request: str, screen: Screen, done: Sequence[str]) -> list[PilotStep]:
        self.done_seen.append(list(done))
        steps = next(self._rounds)
        if steps is None:
            raise PlannerUnavailableError("down")
        return steps


class FakeStopSwitch:
    def __init__(self, stop_after_checks: int | None = None) -> None:
        self._stop_after = stop_after_checks
        self.checks = 0
        self.started = self.ended = False
        self.paused_count = 0

    def start(self) -> None:
        self.started = True

    def end(self) -> None:
        self.ended = True

    def stop_requested(self) -> bool:
        self.checks += 1
        return self._stop_after is not None and self.checks > self._stop_after

    @contextmanager
    def paused(self) -> Iterator[None]:
        self.paused_count += 1
        yield


class FixedConfirmer:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.questions: list[str] = []

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answer


class PilotActionTest(unittest.TestCase):
    def run_pilot(
        self,
        rounds: list[list[PilotStep] | None],
        stop: FakeStopSwitch | None = None,
        confirm: bool = False,
    ) -> ActionResult:
        self.desktop = RecordingDesktop()
        self.planner = ScriptedPlanner(rounds)
        self.stop = stop or FakeStopSwitch()
        self.confirmer = FixedConfirmer(confirm)
        pilot = PilotAction(
            FixedScreen(), self.desktop, self.planner, self.stop, self.confirmer,
            sleep=lambda _: None,
        )  # fmt: skip
        return pilot.execute(Command("pilot", text="escreve oi no bloco de notas"))

    def test_does_the_steps_screen_by_screen_until_done(self) -> None:
        result = self.run_pilot(
            [
                [PilotStep(TYPE, 1, "oi"), PilotStep(PRESS, text="enter")],
                [PilotStep(DONE, text="escrevi oi")],
            ]
        )

        self.assertEqual(ActionResult.done("escrevi oi"), result)
        self.assertEqual(["type 1 oi", "press enter"], self.desktop.actions)
        self.assertEqual(
            ["typed into #1 'Editor de texto'", "pressed enter"], self.planner.done_seen[1]
        )
        self.assertTrue(self.stop.started and self.stop.ended)
        self.assertEqual([], self.confirmer.questions)

    def test_asks_before_deleting_and_does_nothing_on_no(self) -> None:
        result = self.run_pilot([[PilotStep(CLICK, 2), PilotStep(DONE, text="x")]])

        self.assertEqual(ActionResult.failed(DECLINED_REPLY), result)
        self.assertEqual(["O piloto quer clicar em 'Excluir'. Pode?"], self.confirmer.questions)
        self.assertEqual([], self.desktop.actions)

    def test_deletes_after_a_yes(self) -> None:
        result = self.run_pilot(
            [[PilotStep(CLICK, 2), PilotStep(DONE, text="apaguei")]], confirm=True
        )

        self.assertEqual(ActionResult.done("apaguei"), result)
        self.assertEqual(["click 2"], self.desktop.actions)

    def test_stops_at_once_when_the_user_asks(self) -> None:
        steps = [PilotStep(PRESS, text="tab"), PilotStep(PRESS, text="tab")]
        result = self.run_pilot([steps], stop=FakeStopSwitch(stop_after_checks=1))

        self.assertEqual(ActionResult.failed(STOPPED_REPLY), result)
        self.assertEqual(["press tab"], self.desktop.actions)
        self.assertTrue(self.stop.ended)

    def test_reports_when_claude_is_down(self) -> None:
        self.assertEqual(ActionResult.failed(PLANNER_UNAVAILABLE_REPLY), self.run_pilot([None]))

    def test_gives_up_after_the_last_screen(self) -> None:
        result = self.run_pilot([[PilotStep(PRESS, text="tab")]] * 8)

        self.assertEqual("failed", result.status)
        self.assertEqual(8, len(self.desktop.actions))

    def test_needs_a_request(self) -> None:
        pilot = PilotAction(
            FixedScreen(), RecordingDesktop(), ScriptedPlanner([]), FakeStopSwitch(),
            FixedConfirmer(False),
        )  # fmt: skip
        self.assertEqual("failed", pilot.execute(Command("pilot", text="  ")).status)
