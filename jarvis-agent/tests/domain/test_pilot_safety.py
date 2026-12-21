import unittest

from jarvis_agent.domain.pilot import PilotStep, PilotStepKind, Screen, ScreenControl
from jarvis_agent.domain.pilot_safety import confirmation_question

SCREEN = Screen(
    "Loja",
    (
        ScreenControl(1, "Salvar", "Button"),
        ScreenControl(2, "Excluir conversa", "Button"),
        ScreenControl(3, "Finalizar pedido", "Button"),
        ScreenControl(4, "", "Edit", is_password=True),
        ScreenControl(5, "Pesquisar", "Edit"),
        ScreenControl(6, "Número do cartão", "Edit"),
        ScreenControl(7, "Esvaziar Lixeira", "MenuItem"),
    ),
)


def ask(kind: PilotStepKind, control: int | None = None, text: str = "") -> str | None:
    return confirmation_question(PilotStep(kind, control, text), SCREEN)


class PilotSafetyTest(unittest.TestCase):
    def test_everyday_steps_run_without_asking(self) -> None:
        self.assertIsNone(ask(PilotStepKind.CLICK, 1))
        self.assertIsNone(ask(PilotStepKind.TYPE, 5, "previsão do tempo"))
        self.assertIsNone(ask(PilotStepKind.PRESS, text="ctrl+t"))
        self.assertIsNone(ask(PilotStepKind.SCROLL, text="down"))

    def test_asks_before_paying_deleting_or_touching_passwords(self) -> None:
        for step in (
            PilotStep(PilotStepKind.CLICK, 2),
            PilotStep(PilotStepKind.CLICK, 3),
            PilotStep(PilotStepKind.CLICK, 7),
            PilotStep(PilotStepKind.TYPE, 4, "abc"),
            PilotStep(PilotStepKind.TYPE, 6, "1234"),
            PilotStep(PilotStepKind.TYPE, 5, "4111 1111 1111 1111"),
            PilotStep(PilotStepKind.PRESS, text="Shift + Delete"),
        ):
            with self.subTest(step=step):
                self.assertIsNotNone(confirmation_question(step, SCREEN))

    def test_asks_when_the_control_is_not_on_screen(self) -> None:
        self.assertEqual(
            "O piloto quer clicar em um campo sem nome. Pode?", ask(PilotStepKind.CLICK, 99)
        )
