import unittest

from minerva_agent.application.model_router import ModelRouter
from minerva_agent.domain.complexity_rule import ComplexityRule
from minerva_agent.domain.errors import PlannerUnavailableError
from tests.fakes import ScriptedModel


def accept_ok(reply: str) -> str | None:
    return reply if reply == "ok" else None


class ModelRouterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.local = ScriptedModel("local", "ok")
        self.cloud = ScriptedModel("claude_code", "ok")
        self.rule = ComplexityRule(keywords=("complexo",))

    def router(self) -> ModelRouter:
        models = {"local": self.local, "claude_code": self.cloud}
        return ModelRouter(models, ["local", "claude_code"], ["claude_code", "local"], self.rule)

    def test_simple_request_goes_to_the_local_model_only(self) -> None:
        reply = self.router().ask("free_text", "abre", "sys", "abre", accept_ok)

        self.assertEqual("ok", reply)
        self.assertEqual([("sys", "abre")], self.local.prompts)
        self.assertEqual([], self.cloud.prompts)

    def test_complex_request_starts_with_claude_code(self) -> None:
        self.router().ask("free_text", "algo complexo", "sys", "p", accept_ok)

        self.assertEqual(1, len(self.cloud.prompts))
        self.assertEqual([], self.local.prompts)

    def test_falls_back_when_a_model_fails(self) -> None:
        self.local.reply = None

        reply = self.router().ask("free_text", "abre", "sys", "p", accept_ok)

        self.assertEqual("ok", reply)
        self.assertEqual(1, len(self.cloud.prompts))

    def test_passes_an_unusable_reply_or_escalation_on(self) -> None:
        self.local.reply = "escalate"

        reply = self.router().ask("free_text", "abre", "sys", "p", accept_ok)

        self.assertEqual("ok", reply)
        self.assertEqual(1, len(self.cloud.prompts))

    def test_returns_none_when_every_model_passes(self) -> None:
        self.local.reply = self.cloud.reply = "escalate"

        self.assertIsNone(self.router().ask("free_text", "abre", "sys", "p", accept_ok))

    def test_raises_when_no_model_answers(self) -> None:
        self.local.reply = self.cloud.reply = None

        with self.assertRaises(PlannerUnavailableError):
            self.router().ask("free_text", "abre", "sys", "p", accept_ok)

    def test_rejects_an_order_with_an_unknown_model(self) -> None:
        with self.assertRaisesRegex(ValueError, "gpt"):
            ModelRouter({"local": self.local}, ["local"], ["gpt"], self.rule)
