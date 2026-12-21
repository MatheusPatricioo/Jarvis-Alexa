import unittest

from jarvis_agent.domain.command import Command
from jarvis_agent.domain.phrase import normalize_phrase
from jarvis_agent.infrastructure.portuguese_command_matcher import PortugueseCommandMatcher


class PortugueseCommandMatcherTest(unittest.TestCase):
    def setUp(self) -> None:
        self.matcher = PortugueseCommandMatcher(
            app_names=["chrome", "vscode", "steam"], routine_names=["arrived_home"]
        )

    def match(self, spoken: str) -> Command | None:
        return self.matcher.match(normalize_phrase(spoken))

    def test_opens_known_app_without_model(self) -> None:
        self.assertEqual(Command("open_app", target="chrome"), self.match("Abre o Chrome!"))
        self.assertEqual(Command("open_app", target="vscode"), self.match("abrir o VS Code"))

    def test_opens_spoken_domain(self) -> None:
        expected = Command("open_url", target="https://youtube.com")
        self.assertEqual(expected, self.match("abre youtube.com"))
        self.assertEqual(expected, self.match("abre o site youtube ponto com"))

    def test_locks_the_pc(self) -> None:
        self.assertEqual(Command("lock_computer"), self.match("bloqueia o PC"))
        self.assertEqual(Command("lock_computer"), self.match("trava a tela"))

    def test_runs_named_routine(self) -> None:
        self.assertEqual(Command("arrived_home"), self.match("rotina arrived home"))

    def test_unknown_phrases_go_to_the_model(self) -> None:
        for spoken in (
            "abre o spotify",  # app not in the catalog
            "abre o site do youtube",  # no domain: Claude knows the address, the matcher does not
            "rotina modo jogo",  # no such routine
            "que horas são",
            "",
        ):
            with self.subTest(spoken=spoken):
                self.assertIsNone(self.match(spoken))

    def test_hands_piloto_requests_to_pilot_mode(self) -> None:
        self.assertEqual(
            Command("pilot", text="abre o bloco de notas e escreve oi"),
            self.match("Piloto, abre o bloco de notas e escreve oi"),
        )
        self.assertEqual(
            Command("pilot", text="fecha a aba"), self.match("modo piloto fecha a aba")
        )
