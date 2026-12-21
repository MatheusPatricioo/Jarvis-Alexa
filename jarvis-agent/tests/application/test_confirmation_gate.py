import unittest

from jarvis_agent.application.confirmation_gate import (
    ConfirmationGate,
    Policy,
    Risk,
    load_policies,
)


class FixedConfirmer:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.questions: list[str] = []

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answer


class ConfirmationGateTest(unittest.TestCase):
    def test_owner_decision_asks_before_admin_and_deleting(self) -> None:
        confirmer = FixedConfirmer(answer=False)
        gate = ConfirmationGate(confirmer)

        self.assertTrue(gate.allows(Risk.SAFE, "abrir o bloco de notas?"))
        self.assertTrue(gate.allows(Risk.SENSITIVE, "mudar o volume?"))
        self.assertFalse(gate.allows(Risk.ELEVATED, "dar permissão de administrador?"))
        self.assertFalse(gate.allows(Risk.DESTRUCTIVE, "apagar a pasta?"))
        self.assertEqual(2, len(confirmer.questions))

    def test_a_yes_lets_it_run(self) -> None:
        self.assertTrue(ConfirmationGate(FixedConfirmer(True)).allows(Risk.DESTRUCTIVE, "x?"))

    def test_policies_from_env_can_refuse_without_asking(self) -> None:
        confirmer = FixedConfirmer(answer=True)
        gate = ConfirmationGate(confirmer, load_policies({"CONFIRM_ELEVATED": "deny"}))

        self.assertFalse(gate.allows(Risk.ELEVATED, "x?"))
        self.assertEqual([], confirmer.questions)
        self.assertEqual(Policy.ASK, load_policies({})[Risk.DESTRUCTIVE])
        with self.assertRaises(ValueError):
            load_policies({"CONFIRM_DESTRUCTIVE": "talvez"})
