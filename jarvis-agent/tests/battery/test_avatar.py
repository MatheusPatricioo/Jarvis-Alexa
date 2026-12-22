import unittest

from minerva_agent.areas.avatar import avatar_area
from tests.battery.harness import assert_not_silent, build_voice_path


class FakeAvatarControl:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def show(self) -> None:
        self.calls.append("show")

    def hide(self) -> None:
        self.calls.append("hide")

    def open_studio(self) -> None:
        self.calls.append("studio")

    def use_preset(self, spoken_name: str) -> str | None:
        self.calls.append(f"preset:{spoken_name}")
        known = {"ultron": "Ultron", "cinema mode": "Cinema Mode", "focus mode": "Focus Mode"}
        return known.get(spoken_name)

    def set_form(self, level: int) -> None:
        self.calls.append(f"form:{level}")


class AvatarBatteryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.control = FakeAvatarControl()
        self.path = build_voice_path(areas=[avatar_area(self.control)])

    def test_phrases_run_without_ai(self) -> None:
        cases = {
            "mostra o avatar": "show",
            "abre o avatar": "show",
            "esconde o avatar": "hide",
            "fecha a bolinha": "hide",
            "abre o estúdio do avatar": "studio",
            "abre o avatar studio": "studio",
            "muda o avatar para Ultron": "preset:ultron",
            "troca o avatar pro ultron": "preset:ultron",
            "modo cinema": "preset:cinema mode",
            "ativa o modo foco": "preset:focus mode",
            "ascende": "form:3",
            "forma divina": "form:3",
            "modo ascensão": "form:3",
            "ascensão completa": "form:4",
            "volta pro orbe": "form:1",
            "forma compacta": "form:1",
            "forma automática": "form:0",
        }
        for phrase, call in cases.items():
            with self.subTest(phrase):
                self.control.calls.clear()
                outcome = self.path.say(phrase)
                assert_not_silent(outcome, self.path.notices)
                self.assertFalse(self.path.asked_ai)
                self.assertEqual([call], self.control.calls)

    def test_an_unknown_look_is_said_not_guessed(self) -> None:
        outcome = self.path.say("muda o avatar para banana")

        assert outcome is not None
        self.assertEqual("failed", outcome.result.status)
        assert_not_silent(outcome, self.path.notices)

    def test_switching_says_the_new_look(self) -> None:
        outcome = self.path.say("muda o avatar para ultron")

        assert outcome is not None
        self.assertEqual("Avatar trocado para Ultron.", outcome.result.detail)

    def test_the_ai_may_pick_the_avatar_but_only_known_commands(self) -> None:
        self.path.say("deixa a minerva com cara de ultron", '{"action": "avatar", "target": "preset:Ultron"}')
        self.assertEqual(["preset:Ultron"], self.control.calls)

        self.control.calls.clear()
        self.path.say("apaga a tela da minerva", '{"action": "avatar", "target": "rm -rf"}')
        self.assertEqual([], self.control.calls)

        self.path.say("vira um deus", '{"action": "avatar", "target": "form:9"}')
        self.assertEqual([], self.control.calls)

    def test_ascending_says_the_new_form(self) -> None:
        outcome = self.path.say("ascende")

        assert outcome is not None
        self.assertEqual("Forma ascendida.", outcome.result.detail)
