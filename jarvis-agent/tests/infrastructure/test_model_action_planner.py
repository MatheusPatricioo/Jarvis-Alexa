import unittest

from minerva_agent.application.model_router import ModelRouter
from minerva_agent.areas.complex import real_answer
from minerva_agent.domain.action_plan import ActionPlan
from minerva_agent.domain.complexity_rule import ComplexityRule
from minerva_agent.infrastructure.model_action_planner import (
    ModelActionPlanner,
    PlannerAction,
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

    def test_none_is_passed_on_to_the_next_model(self) -> None:
        reply = '{"action": "none", "target": ""}'

        self.assertIsNone(parse_action_reply(reply, ACTIONS))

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
    def test_keeps_the_app_list_out_and_escalates_to_the_next_model(self) -> None:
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
        self.assertNotIn("chrome, spotify", system)
        self.assertEqual("abre o g1", prompt)

    def test_claude_is_asked_whenever_the_local_model_has_nothing(self) -> None:
        # Live: the local model said "não sei fazer isso ainda" and Claude was never asked.
        answer = PlannerAction("answer", "answer a question", real_answer)
        local_replies = {
            "none": '{"action": "none", "target": ""}',
            "dont know": '{"action": "answer", "target": "Não sei a previsão de amanhã."}',
            "too slow": None,  # a timeout: OllamaModel raises PlannerUnavailableError
            "garbage": "hmm",
        }
        for case, local_reply in local_replies.items():
            with self.subTest(case=case):
                local = ScriptedModel("local", local_reply)
                cloud = ScriptedModel(
                    "claude_code", '{"action": "answer", "target": "Amanhã: 24 graus, sol."}'
                )
                router = ModelRouter(
                    {"local": local, "claude_code": cloud},
                    ["local", "claude_code"],
                    ["claude_code", "local"],
                    ComplexityRule(),
                )

                plan = ModelActionPlanner(router, [answer]).plan("previsão do tempo amanhã")

                self.assertEqual(ActionPlan.run("answer", "Amanhã: 24 graus, sol."), plan)
                self.assertEqual(1, len(cloud.prompts))

    def test_no_usable_reply_means_no_matching_action(self) -> None:
        local = ScriptedModel("local", "não sei")
        router = ModelRouter({"local": local}, ["local"], ["local"], ComplexityRule())

        self.assertEqual(
            ActionPlan.no_matching_action(), ModelActionPlanner(router, ACTIONS).plan("x")
        )
