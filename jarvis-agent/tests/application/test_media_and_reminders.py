import unittest
from collections.abc import Callable

from jarvis_agent.application.actions.media_control import MediaControlAction
from jarvis_agent.application.actions.set_reminder import SetReminderAction
from jarvis_agent.areas.reminders import reminder_rule
from jarvis_agent.areas.system import RULES
from jarvis_agent.domain.command import Command


def system_match(phrase: str) -> Command | None:
    return next((command for rule in RULES if (command := rule(phrase))), None)


class MediaTest(unittest.TestCase):
    def test_phrases_press_the_media_key(self) -> None:
        cases = {
            "pausa a musica": "play_pause",
            "pausa": "play_pause",
            "continua o video": "play_pause",
            "proxima musica": "next",
            "pula essa musica": "next",
            "musica anterior": "previous",
            "volta a musica": "previous",
        }
        for phrase, key in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(Command("media_control", target=key), system_match(phrase))
        # In a conversation "continua" means "keep talking": it goes to the AI.
        self.assertIsNone(system_match("continua"))

    def test_the_action_presses_only_known_keys(self) -> None:
        pressed: list[str] = []
        action = MediaControlAction(pressed.append)

        self.assertEqual("done", action.execute(Command("media_control", target="next")).status)
        self.assertEqual("failed", action.execute(Command("media_control", "shutdown")).status)
        self.assertEqual(["next"], pressed)


class ReminderTest(unittest.TestCase):
    def test_phrases_become_seconds_and_what_to_remind(self) -> None:
        cases = {
            "me lembra de tirar a pizza daqui a 10 minutos": "600:tirar a pizza",
            "daqui a cinco minutos me avisa de ligar pro joao": "300:ligar pro joao",
            "me lembra de beber agua em meia hora": "1800:beber agua",
            "coloca um timer de 30 segundos": "30:",
            "timer de 2 horas": "7200:",
        }
        for phrase, target in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(Command("set_reminder", target=target), reminder_rule(phrase))
        self.assertIsNone(reminder_rule("abre o spotify"))
        self.assertIsNone(reminder_rule("coloca um alarme para 7 horas"))  # at 7, not in 7 h

    def test_speaks_the_reminder_when_the_time_runs_out(self) -> None:
        said: list[str] = []
        started: list[tuple[float, Callable[[], None]]] = []
        action = SetReminderAction(said.append, lambda s, then: started.append((s, then)))

        result = action.execute(Command("set_reminder", target="600:tirar a pizza"))

        self.assertEqual("Combinado, te aviso em 10 minutos.", result.detail)
        self.assertEqual(600, started[0][0])
        started[0][1]()
        self.assertEqual(["Lembrete: tirar a pizza."], said)

    def test_refuses_times_it_cannot_keep(self) -> None:
        action = SetReminderAction(print, lambda s, then: None)
        for target in ("0:x", "abc:x", "999999:x", ""):
            with self.subTest(target=target):
                result = action.execute(Command("set_reminder", target=target))
                self.assertEqual("failed", result.status)
