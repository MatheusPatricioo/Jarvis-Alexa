import unittest

from jarvis_agent.application.model_router import ModelRouter
from jarvis_agent.domain.action_plan import ActionPlan
from jarvis_agent.domain.complexity_rule import ComplexityRule
from jarvis_agent.infrastructure.model_action_planner import (
    ModelActionPlanner,
    default_planner_actions,
    parse_action_reply,
)
from tests.fakes import ScriptedModel

APPS = ["chrome", "spotify"]
ACTIONS = default_planner_actions(APPS)


class ParseActionReplyTest(unittest.TestCase):
    def test_reads_json_even_inside_a_code_fence(self) -> None:
        reply = '```json\n{"action": "open_app", "target": "chrome"}\n```'

        self.assertEqual(ActionPlan.run("open_app", "chrome"), parse_action_reply(reply, ACTIONS))

    def test_none_means_no_matching_action(self) -> None:
        reply = '{"action": "none", "target": ""}'

        self.assertEqual(ActionPlan.no_matching_action(), parse_action_reply(reply, ACTIONS))

    def test_unusable_replies_are_passed_on(self) -> None:
        for reply in (
            '{"action": "escalate", "target": ""}',
            '{"action": "open_app", "target": "notepad"}',
            '{"action": "run_shell", "target": "del C:"}',
            '{"action": "open_url"}',
            "abro o chrome pra você",
            "{not json}",
        ):
            with self.subTest(reply=reply):
                self.assertIsNone(parse_action_reply(reply, ACTIONS))


class ModelActionPlannerTest(unittest.TestCase):
    def test_lists_the_apps_and_escalates_to_the_next_model(self) -> None:
        local = ScriptedModel("local", '{"action": "escalate", "target": ""}')
        cloud = ScriptedModel("claude_code", '{"action": "open_url", "target": "https://g1.com"}')
        router = ModelRouter(
            {"local": local, "claude_code": cloud},
            ["local", "claude_code"],
            ["claude_code"],
            ComplexityRule(),
        )

        plan = ModelActionPlanner(router, ACTIONS).plan("abre o g1")

        self.assertEqual(ActionPlan.run("open_url", "https://g1.com"), plan)
        system, prompt = local.prompts[0]
        self.assertIn("chrome, spotify", system)
        self.assertEqual("abre o g1", prompt)

    def test_no_usable_reply_means_no_matching_action(self) -> None:
        local = ScriptedModel("local", "não sei")
        router = ModelRouter({"local": local}, ["local"], ["local"], ComplexityRule())

        self.assertEqual(
            ActionPlan.no_matching_action(), ModelActionPlanner(router, ACTIONS).plan("x")
        )
