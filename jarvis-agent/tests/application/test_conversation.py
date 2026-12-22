import unittest

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.conversation import Conversation, Turn
from minerva_agent.application.manual_activation import ManualActivation
from minerva_agent.application.model_router import ModelRouter
from minerva_agent.application.process_utterance import ProcessUtteranceUseCase
from minerva_agent.areas.complex import ANSWER
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.complexity_rule import ComplexityRule
from minerva_agent.infrastructure.model_action_planner import (
    ModelActionPlanner,
    default_planner_actions,
)
from tests.fakes import FixedResultAction, RecordingAvatar, ScriptedModel


class NoMatch:
    def match(self, phrase: str) -> None:
        return None


class ConversationTest(unittest.TestCase):
    def test_keeps_the_last_turns_and_forgets_after_a_long_pause(self) -> None:
        now = [0.0]
        conversation = Conversation(max_turns=2, idle_s=300, clock=lambda: now[0])
        for said in ("um", "dois", "tres"):
            conversation.add(said, "ok")

        self.assertEqual([Turn("dois", "ok"), Turn("tres", "ok")], conversation.turns())
        now[0] += 301
        self.assertEqual([], conversation.turns())

    def test_a_follow_up_reaches_the_model_with_what_it_follows(self) -> None:
        conversation = Conversation()
        answer = FixedResultAction("free_text", ActionResult.reply("Amanhã faz 24 graus."))
        use_case = ProcessUtteranceUseCase(
            "minerva",
            NoMatch(),
            ActionRegistry([answer]),
            [],
            RecordingAvatar(),
            manual_activation=ManualActivation(),
            conversation=conversation,
        )
        use_case.execute("Minerva, vai chover amanhã?", "pc-mic-1")
        model = ScriptedModel("local", '{"action": "open_url", "target": "https://g1.com"}')
        router = ModelRouter({"local": model}, ["local"], ["local"], ComplexityRule())

        ModelActionPlanner(router, default_planner_actions([]), conversation).plan("e em sao paulo")

        _, prompt = model.prompts[0]
        self.assertIn("Dono: vai chover amanha", prompt)
        self.assertIn("Minerva: Amanhã faz 24 graus.", prompt)
        self.assertTrue(prompt.endswith("Frase atual: e em sao paulo"))

    def test_a_follow_up_of_a_hard_question_goes_to_the_strong_model(self) -> None:
        conversation = Conversation()
        conversation.add("quem foi santos dumont", "Um inventor brasileiro.")
        local = ScriptedModel("local", '{"action": "answer", "target": "O telefone."}')
        claude = ScriptedModel("claude_code", '{"action": "answer", "target": "O 14-Bis."}')
        router = ModelRouter(
            {"local": local, "claude_code": claude},
            ["local", "claude_code"],
            ["claude_code", "local"],
            ComplexityRule(keywords=("quem foi",)),
        )
        actions = [*default_planner_actions([]), ANSWER]

        plan = ModelActionPlanner(router, actions, conversation).plan("e o que ele inventou")

        self.assertEqual("O 14-Bis.", plan.target)
        self.assertEqual([], local.prompts)
