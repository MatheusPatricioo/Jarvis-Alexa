"""System battery: time, volume, lock variants, terminal and Windows settings, by voice."""

import unittest
from datetime import datetime

from minerva_agent.application.confirmation_gate import ConfirmationGate, Policy, Risk
from minerva_agent.areas.system import build_system_area
from tests.battery.harness import VoicePath, assert_not_silent, build_voice_path
from tests.fakes import RecordingUrlOpener

NOW = datetime(2026, 12, 21, 14, 5)  # a Monday


class RecordingVolume:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def up(self) -> None:
        self.calls.append("up")

    def down(self) -> None:
        self.calls.append("down")

    def mute(self) -> None:
        self.calls.append("mute")

    def unmute(self) -> None:
        self.calls.append("unmute")

    def set_level(self, percent: int) -> None:
        self.calls.append(str(percent))


class RecordingTerminal:
    def __init__(self) -> None:
        self.opened: list[bool] = []
        self.ran: list[tuple[str, bool]] = []

    def open(self, elevated: bool) -> None:
        self.opened.append(elevated)

    def run(self, command: str, elevated: bool) -> None:
        self.ran.append((command, elevated))


class ScriptedConfirmer:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.questions: list[str] = []

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answer


class SystemBatteryTest(unittest.TestCase):
    def build(self, answer: bool = True, policies: dict[Risk, Policy] | None = None) -> VoicePath:
        self.volume, self.terminal = RecordingVolume(), RecordingTerminal()
        self.settings, self.confirmer = RecordingUrlOpener(), ScriptedConfirmer(answer)
        area = build_system_area(
            {},
            ConfirmationGate(self.confirmer, policies or {}),
            clock=lambda: NOW,
            volume=self.volume,
            terminal=self.terminal,
            settings_opener=self.settings,
        )
        return build_voice_path(areas=[area])

    def setUp(self) -> None:
        self.path = self.build()

    def say_without_ai(self, phrase: str) -> str:
        """Says the phrase, checks it was not silent nor sent to the AI; returns the detail."""
        outcome = self.path.say(phrase)
        assert_not_silent(outcome, self.path.notices)
        self.assertFalse(self.path.asked_ai, phrase)
        assert outcome is not None
        return outcome.result.detail

    def test_time(self) -> None:
        for phrase in ("que horas são", "Que horas são?", "que hora é", "me diz as horas"):
            with self.subTest(phrase):
                self.assertEqual("São 14 horas e 5 minutos.", self.say_without_ai(phrase))
        self.assertIn("São 14 horas e 5 minutos.", self.path.notices.messages)

    def test_date(self) -> None:
        for phrase in ("que dia é hoje", "qual a data de hoje", "qual é a data de hoje?"):
            with self.subTest(phrase):
                self.assertEqual(
                    "Hoje é segunda-feira, 21 de dezembro de 2026.", self.say_without_ai(phrase)
                )

    def test_volume(self) -> None:
        cases = {
            "aumenta o volume": "up",
            "sobe o som": "up",
            "abaixa o volume": "down",
            "diminui o volume": "down",
            "volume em 30": "30",
            "coloca o volume em 75%": "75",
            "volume para 0": "0",
            "muta": "mute",
            "tira o som": "mute",
            "silencia": "mute",
            "desmuta": "unmute",
            "volta o som": "unmute",
        }
        for phrase, call in cases.items():
            with self.subTest(phrase):
                self.say_without_ai(phrase)
                self.assertEqual(call, self.volume.calls[-1])

    def test_volume_above_100_fails_with_a_message(self) -> None:
        outcome = self.path.say("volume em 300")

        assert_not_silent(outcome, self.path.notices)
        self.assertEqual("failed", outcome.result.status if outcome else None)
        self.assertEqual([], self.volume.calls)

    def test_lock_variants(self) -> None:
        phrases = ("bloqueia o computador", "Bloqueio o computador.", "trava a tela",
                   "bloquear o pc", "trave a máquina")  # fmt: skip
        for count, phrase in enumerate(phrases, start=1):
            with self.subTest(phrase):
                self.say_without_ai(phrase)
                self.assertEqual(count, self.path.locker.lock_count)

    def test_open_terminal(self) -> None:
        for phrase in ("abre um prompt", "abre o terminal", "abre o powershell", "abra o cmd"):
            with self.subTest(phrase):
                self.say_without_ai(phrase)
        self.assertEqual([False] * 4, self.terminal.opened)
        self.assertEqual([], self.confirmer.questions)

    def test_run_command_in_terminal(self) -> None:
        self.say_without_ai("roda o comando ipconfig no terminal")
        self.say_without_ai("executa ping google ponto com no prompt")

        self.assertEqual([("ipconfig", False), ("ping google.com", False)], self.terminal.ran)
        self.assertEqual([], self.confirmer.questions)

    def test_destructive_command_runs_after_yes(self) -> None:
        self.say_without_ai("roda o comando del arquivo.txt no terminal")

        self.assertEqual([("del arquivo.txt", False)], self.terminal.ran)
        self.assertIn("pode apagar", self.confirmer.questions[0])

    def test_destructive_command_refused_on_no(self) -> None:
        self.path = self.build(answer=False)

        detail = self.say_without_ai("executa remove item pasta no terminal")

        self.assertEqual([], self.terminal.ran)
        self.assertIn("não foi confirmado", detail)
        self.assertTrue(self.path.notices.messages)

    def test_admin_terminal_asks_before_uac(self) -> None:
        self.say_without_ai("abre o terminal como administrador")
        self.say_without_ai("roda ipconfig no terminal como administrador")

        self.assertEqual([True], self.terminal.opened)
        self.assertEqual([("ipconfig", True)], self.terminal.ran)
        self.assertEqual(2, len(self.confirmer.questions))

    def test_admin_refused_on_no_never_opens_uac(self) -> None:
        self.path = self.build(answer=False)

        self.say_without_ai("abre o powershell como administrador")
        self.say_without_ai("roda ipconfig no terminal como administrador")

        self.assertEqual([], self.terminal.opened)
        self.assertEqual([], self.terminal.ran)

    def test_deny_policy_refuses_without_asking(self) -> None:
        self.path = self.build(policies={Risk.SENSITIVE: Policy.DENY, Risk.ELEVATED: Policy.DENY})

        self.say_without_ai("roda o comando dir no terminal")
        self.say_without_ai("abre o terminal como administrador")

        self.assertEqual(([], []), (self.terminal.ran, self.terminal.opened))
        self.assertEqual([], self.confirmer.questions)

    def test_settings_pages(self) -> None:
        cases = {
            "abre as configurações de som": "ms-settings:sound",
            "abre as configurações de bluetooth": "ms-settings:bluetooth",
            "abre as configurações de wi-fi": "ms-settings:network-wifi",
            "abre as configurações de tela": "ms-settings:display",
            "abre as configurações de privacidade do microfone": "ms-settings:privacy-microphone",
            "abre as configurações da câmera": "ms-settings:privacy-webcam",
            "abre as configurações de notificações": "ms-settings:notifications",
            "abre as configurações de aplicativos padrão": "ms-settings:defaultapps",
            "abre as configurações de atualização": "ms-settings:windowsupdate",
            "abre as configurações": "ms-settings:",
        }
        for phrase, uri in cases.items():
            with self.subTest(phrase):
                self.say_without_ai(phrase)
                self.assertEqual(uri, self.settings.opened_urls[-1])

    def test_permission_opens_the_page_and_says_what_to_toggle(self) -> None:
        detail = self.say_without_ai("dá permissão de microfone para o Discord")

        self.assertEqual(["ms-settings:privacy-microphone"], self.settings.opened_urls)
        self.assertIn("ative o acesso ao microfone para o discord", detail)

    def test_unknown_settings_page_is_shown(self) -> None:
        outcome = self.path.say("abre as configurações de impressora")

        assert_not_silent(outcome, self.path.notices)
        self.assertEqual([], self.settings.opened_urls)

    def test_ai_can_pick_a_system_action(self) -> None:
        outcome = self.path.say(
            "deixa o som mais baixinho", '{"action": "set_volume", "target": "down"}'
        )

        self.assertTrue(self.path.asked_ai)
        self.assertEqual("done", outcome.result.status if outcome else None)
        self.assertEqual(["down"], self.volume.calls)

    def test_ai_can_never_run_a_command(self) -> None:
        outcome = self.path.say(
            "limpa a pasta temp", '{"action": "run_in_terminal", "target": "dir"}'
        )

        assert_not_silent(outcome, self.path.notices)
        self.assertEqual([], self.terminal.ran)
