"""Complex requests: general questions answered by the AI and several steps in one phrase."""

import json
import unittest

from minerva_agent.application.actions.free_text import PLANNER_UNAVAILABLE_REPLY
from minerva_agent.areas import ActionArea
from minerva_agent.areas.complex import build_complex_area
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.infrastructure.model_action_planner import PlannerAction
from tests.battery.harness import assert_not_silent, build_voice_path
from tests.fakes import FixedResultAction


def answer(text: str) -> str:
    return json.dumps({"action": "answer", "target": text})


def steps(*pairs: tuple[str, str]) -> str:
    return json.dumps({"steps": [{"action": a, "target": t} for a, t in pairs]})


class ComplexBatteryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = FixedResultAction("open_folder", ActionResult.done("pasta aberta"))
        self.search = FixedResultAction("search_web", ActionResult.done("pesquisa aberta"))
        self.weather = FixedResultAction("weather", ActionResult.failed("sem rede agora"))
        stand_ins = ActionArea(
            actions=[self.folder, self.search, self.weather],
            planner_actions=[
                PlannerAction("open_folder", "open a folder"),
                PlannerAction("search_web", "search the web"),
                PlannerAction("weather", "weather of a city"),
            ],
        )
        self.path = build_voice_path(areas=[build_complex_area(), stand_ins])

    def test_general_questions_are_answered_aloud(self) -> None:
        for phrase, reply in (
            ("quanto é 15% de 230", "15% de 230 é 34,5."),
            ("quem foi Santos Dumont", "Foi um inventor brasileiro, pioneiro da aviação."),
            ("explica o que é uma API", "É um jeito de um programa conversar com outro."),
        ):
            with self.subTest(phrase=phrase):
                self.path.notices.messages.clear()

                outcome = self.path.say(phrase, answer(reply))

                assert outcome is not None
                self.assertEqual(("done", True), (outcome.result.status, outcome.result.shown))
                self.assertEqual([reply], self.path.notices.messages)

    def test_markdown_never_reaches_the_voice(self) -> None:
        self.path.say("explica o que é uma API", answer("**API** é uma `interface`."))

        self.assertEqual(["API é uma interface."], self.path.notices.messages)

    def test_question_with_the_ai_down_says_so(self) -> None:
        outcome = self.path.say("quem foi Santos Dumont", model_reply=None)

        assert_not_silent(outcome, self.path.notices)
        self.assertIn(PLANNER_UNAVAILABLE_REPLY, self.path.notices.messages[0])

    def test_single_action_reply_still_works(self) -> None:
        self.path.say("abre o g1", '{"action": "open_url", "target": "https://g1.com"}')

        self.assertEqual(["https://g1.com"], self.path.urls.opened_urls)

    def test_two_apps_in_order(self) -> None:
        outcome = self.path.say(
            "abre o chrome e depois o spotify",
            steps(("open_app", "chrome"), ("open_app", "spotify")),
        )

        self.assertEqual("done", outcome.result.status if outcome else None)
        self.assertEqual(["C:/chrome.exe", "C:/spotify.exe"], self.path.launcher.launched_paths)

    def test_folder_then_search(self) -> None:
        self.path.say(
            "abre a pasta downloads e pesquisa receita de bolo",
            steps(("open_folder", "downloads"), ("search_web", "receita de bolo")),
        )

        self.assertEqual(["downloads"], [c.target for c in self.folder.received_commands])
        self.assertEqual(["receita de bolo"], [c.target for c in self.search.received_commands])

    def test_stops_at_the_failed_step_and_says_which(self) -> None:
        outcome = self.path.say(
            "abre o chrome, depois vê o tempo, depois abre o spotify",
            steps(("open_app", "chrome"), ("weather", "recife"), ("open_app", "spotify")),
        )

        assert_not_silent(outcome, self.path.notices)
        self.assertEqual(["C:/chrome.exe"], self.path.launcher.launched_paths)
        self.assertIn("passo 2 de 3", self.path.notices.messages[0])
        self.assertIn("sem rede agora", self.path.notices.messages[0])

    def test_a_step_outside_the_allowlist_runs_nothing(self) -> None:
        outcome = self.path.say(
            "abre o chrome e apaga tudo",
            steps(("open_app", "chrome"), ("run_shell", "del C:")),
        )

        assert_not_silent(outcome, self.path.notices)
        self.assertEqual([], self.path.launcher.launched_paths)

    def test_too_many_steps_runs_nothing(self) -> None:
        outcome = self.path.say("abre o chrome seis vezes", steps(*[("open_app", "chrome")] * 6))

        assert_not_silent(outcome, self.path.notices)
        self.assertEqual([], self.path.launcher.launched_paths)
        self.assertIn("no máximo 5", self.path.notices.messages[0])

    def test_answer_inside_steps_is_shown(self) -> None:
        self.path.say(
            "abre o chrome e me diz quanto é 2 mais 2",
            steps(("open_app", "chrome"), ("answer", "2 mais 2 é 4.")),
        )

        self.assertEqual(["C:/chrome.exe"], self.path.launcher.launched_paths)
        self.assertEqual(["2 mais 2 é 4."], self.path.notices.messages)
