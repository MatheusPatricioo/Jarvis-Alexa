import unittest

from minerva_agent.application.model_router import ModelRouter
from minerva_agent.domain.complexity_rule import ComplexityRule
from minerva_agent.domain.live_question import is_live_question
from minerva_agent.infrastructure.duckduckgo_search import DuckDuckGoSearch
from minerva_agent.infrastructure.model_action_planner import ModelActionPlanner, PlannerAction

PAGE = b"""<table><tr><td class='result-snippet'>O <b>Flamengo</b> empatou &amp; segue.</td></tr>
<tr><td class="result-snippet">  </td></tr>
<tr><td class='result-snippet'>Segundo texto</td></tr></table>"""


class ScriptedModel:
    name = "local"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete(self, system: str, prompt: str) -> str:
        self.prompts.append(prompt)
        return '{"action": "answer", "target": "Empatou."}'


class LiveQuestionTest(unittest.TestCase):
    def test_live_questions_about_the_world(self) -> None:
        for phrase in ("quem ganhou o jogo do Flamengo ontem?", "quanto está o dólar hoje"):
            with self.subTest(phrase=phrase):
                self.assertTrue(is_live_question(phrase))

    def test_personal_and_timeless_ones_are_not_searched(self) -> None:
        for phrase in ("o que eu tenho hoje", "abre o jogo de ontem", "quem foi Santos Dumont"):
            with self.subTest(phrase=phrase):
                self.assertFalse(is_live_question(phrase))


class DuckDuckGoTest(unittest.TestCase):
    def test_reads_the_snippets_and_hides_secrets_from_the_query(self) -> None:
        sent: list[bytes] = []

        def fetch(url: str, body: bytes, timeout_s: float) -> bytes:
            sent.append(body)
            return PAGE

        found = DuckDuckGoSearch(fetch).snippets("senha: Segredo123 flamengo hoje")

        self.assertEqual(["O Flamengo empatou & segue.", "Segundo texto"], found)
        self.assertNotIn(b"Segredo123", sent[0])

    def test_a_failed_search_gives_nothing(self) -> None:
        def fetch(url: str, body: bytes, timeout_s: float) -> bytes:
            raise OSError("offline")

        self.assertEqual([], DuckDuckGoSearch(fetch).snippets("dolar hoje"))

    def test_the_planner_adds_results_only_to_live_questions(self) -> None:
        model = ScriptedModel()
        router = ModelRouter({"local": model}, ["local"], ["local"], ComplexityRule())
        searched: list[str] = []

        def web(query: str) -> list[str]:
            searched.append(query)
            return ["Flamengo 1 x 1 Independiente"]

        planner = ModelActionPlanner(router, [PlannerAction("answer", "answer")], web=web)
        planner.plan("quem ganhou o jogo do flamengo ontem")
        planner.plan("quem foi santos dumont")

        self.assertIn("- Flamengo 1 x 1 Independiente", model.prompts[0])
        self.assertNotIn("Resultados da web", model.prompts[1])
        self.assertEqual(["quem ganhou o jogo do flamengo ontem"], searched)
