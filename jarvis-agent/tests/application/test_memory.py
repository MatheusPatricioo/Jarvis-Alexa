import tempfile
import unittest
from pathlib import Path

from minerva_agent.application.actions.memory import ForgetAction, RecallAction, RememberAction
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.areas.memory import memory_rule
from minerva_agent.areas.reminders import reminder_rule
from minerva_agent.domain.command import Command
from minerva_agent.infrastructure.json_memory_store import JsonMemoryStore
from tests.application.test_confirmation_gate import FixedConfirmer


class MemoryRuleTest(unittest.TestCase):
    def test_phrases(self) -> None:
        cases = {
            "lembra que a chave reserva fica na gaveta": Command(
                "remember", target="a chave reserva fica na gaveta"
            ),
            "o que voce lembra": Command("recall", target=""),
            "o que voce lembra sobre a chave": Command("recall", target="a chave"),
            "esquece o da chave": Command("forget", target="chave"),
            "esquece tudo": Command("forget", target="*"),
        }
        for phrase, command in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(command, memory_rule(phrase))

    def test_questions_and_timed_reminders_are_not_memories(self) -> None:
        self.assertIsNone(memory_rule("o que voce sabe sobre buracos negros"))
        # The reminders area is tried first and takes this one.
        self.assertIsNotNone(reminder_rule("me lembra que tenho reuniao daqui a 10 minutos"))
        self.assertIsNone(memory_rule("me lembra que tenho reuniao daqui a 10 minutos"))


class MemoryActionsTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(dir=Path(__file__).parent)  # on D, never C
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "memories.json"
        self.store = JsonMemoryStore(self.path)
        remember = RememberAction(self.store)
        remember.execute(Command("remember", target="a chave reserva fica na gaveta"))
        remember.execute(Command("remember", target="o wifi da casa e capivara123"))

    def test_remembers_across_restarts_and_recalls_by_topic(self) -> None:
        recall = RecallAction(JsonMemoryStore(self.path))

        self.assertEqual(
            "a chave reserva fica na gaveta.",
            recall.execute(Command("recall", target="a chave")).detail,
        )
        self.assertIn("wifi", recall.execute(Command("recall", target="")).detail)

    def test_forgets_only_after_a_yes(self) -> None:
        no, yes = FixedConfirmer(False), FixedConfirmer(True)

        ForgetAction(self.store, ConfirmationGate(no)).execute(Command("forget", target="chave"))
        kept = len(self.store.facts())
        ForgetAction(self.store, ConfirmationGate(yes)).execute(Command("forget", target="chave"))

        self.assertEqual(2, kept)
        self.assertEqual(["o wifi da casa e capivara123"], self.store.facts())

    def test_a_broken_file_is_never_written_over(self) -> None:
        self.path.write_text("{broken", encoding="utf-8")

        with self.assertRaises(ValueError):
            RememberAction(self.store).execute(Command("remember", target="x"))
        self.assertEqual("{broken", self.path.read_text(encoding="utf-8"))
