import unittest

from jarvis_agent.domain.errors import PlannerUnavailableError
from jarvis_agent.domain.pilot import PilotStep, PilotStepKind, Screen, ScreenControl
from jarvis_agent.infrastructure.claude_pilot_planner import (
    ClaudePilotPlanner,
    parse_pilot_steps,
)
from tests.infrastructure.test_claude_action_planner import (
    DownClaudeMessages,
    FakeClaudeMessages,
    FakeResponse,
    FakeTextBlock,
)

SCREEN = Screen("Bloco de Notas", (ScreenControl(1, "Editor", "Document"),))


class ParsePilotStepsTest(unittest.TestCase):
    def test_reads_one_step_per_line_and_skips_the_rest(self) -> None:
        reply = """Sure, here you go:
click #3
type #1 "olá {mundo}"
press ctrl+l
scroll Down
wait 500
wait soon
click Salvar
say "abrindo"
done "pronto"
"""
        self.assertEqual(
            [
                PilotStep(PilotStepKind.CLICK, 3),
                PilotStep(PilotStepKind.TYPE, 1, "olá {mundo}"),
                PilotStep(PilotStepKind.PRESS, text="ctrl+l"),
                PilotStep(PilotStepKind.SCROLL, text="down"),
                PilotStep(PilotStepKind.WAIT, text="500"),
                PilotStep(PilotStepKind.SAY, text="abrindo"),
                PilotStep(PilotStepKind.DONE, text="pronto"),
            ],
            parse_pilot_steps(reply),
        )


class ClaudePilotPlannerTest(unittest.TestCase):
    def test_sends_the_screen_and_parses_the_reply(self) -> None:
        response = FakeResponse(content=[FakeTextBlock("click #1")])
        messages = FakeClaudeMessages(response)
        planner = ClaudePilotPlanner(messages, "strong-model")

        steps = planner.next_steps("escreve oi", SCREEN, ["pressed tab"])

        self.assertEqual([PilotStep(PilotStepKind.CLICK, 1)], steps)
        sent = messages.received_params[0]
        self.assertEqual("strong-model", sent["model"])
        content = sent["messages"][0]["content"]
        self.assertIn("#1 Document 'Editor'", content)
        self.assertIn("- pressed tab", content)

    def test_raises_planner_unavailable_when_api_is_down(self) -> None:
        with self.assertRaises(PlannerUnavailableError):
            ClaudePilotPlanner(DownClaudeMessages(), "m").next_steps("x", SCREEN, [])
