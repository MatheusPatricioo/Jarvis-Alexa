import unittest

from minerva_agent.application.model_router import ModelRouter
from minerva_agent.domain.complexity_rule import ComplexityRule
from minerva_agent.domain.pilot import PilotStep, PilotStepKind, Screen, ScreenControl
from minerva_agent.infrastructure.model_pilot_planner import ModelPilotPlanner, parse_pilot_steps
from tests.fakes import ScriptedModel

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


class ModelPilotPlannerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.local = ScriptedModel("local", "click #1")
        self.cloud = ScriptedModel("claude_code", 'done "pronto"')
        self.planner = ModelPilotPlanner(
            ModelRouter(
                {"local": self.local, "claude_code": self.cloud},
                ["local", "claude_code"],
                ["claude_code"],
                ComplexityRule(),
            )
        )

    def test_sends_the_screen_and_parses_the_reply(self) -> None:
        steps = self.planner.next_steps("escreve oi", SCREEN, ["pressed tab"])

        self.assertEqual([PilotStep(PilotStepKind.CLICK, 1)], steps)
        prompt = self.local.prompts[0][1]
        self.assertIn("#1 Document 'Editor'", prompt)
        self.assertIn("- pressed tab", prompt)

    def test_escalation_goes_to_the_next_model(self) -> None:
        self.local.reply = "escalate"

        steps = self.planner.next_steps("x", SCREEN, [])

        self.assertEqual([PilotStep(PilotStepKind.DONE, text="pronto")], steps)

    def test_no_steps_from_any_model_is_an_empty_plan(self) -> None:
        self.local.reply = self.cloud.reply = "escalate"

        self.assertEqual([], self.planner.next_steps("x", SCREEN, []))
