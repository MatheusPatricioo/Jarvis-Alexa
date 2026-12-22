import tempfile
import unittest
from pathlib import Path

from minerva_agent.application.actions.media_control import MediaControlAction
from minerva_agent.application.actions.set_reminder import (
    CancelReminderAction,
    ListRemindersAction,
    ReminderClock,
    SetReminderAction,
)
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.areas.reminders import reminder_rule
from minerva_agent.areas.system import RULES
from minerva_agent.domain.command import Command
from minerva_agent.infrastructure.sqlite_reminders import SqliteReminders
from tests.application.test_confirmation_gate import FixedConfirmer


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

    def test_list_and_cancel_phrases(self) -> None:
        cases = {
            "quais sao os meus lembretes": Command("list_reminders"),
            "tenho algum lembrete": Command("list_reminders"),
            "cancela todos os lembretes": Command("cancel_reminder", target="*"),
            "cancela o lembrete da pizza": Command("cancel_reminder", target="pizza"),
        }
        for phrase, command in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(command, reminder_rule(phrase))


class ReminderStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(dir=Path(__file__).parent)  # on D, never C
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "reminders.db"
        self.now = 1000.0
        self.store = SqliteReminders(self.path)
        self.said: list[str] = []
        self.clock = ReminderClock(self.store, self.said.append, lambda: self.now)

    def test_speaks_the_reminder_once_when_the_time_runs_out(self) -> None:
        action = SetReminderAction(self.store, lambda: self.now)

        result = action.execute(Command("set_reminder", target="600:tirar a pizza"))
        self.clock.fire_due()
        self.now += 600
        self.clock.fire_due()
        self.clock.fire_due()

        self.assertEqual("Combinado, te aviso em 10 minutos.", result.detail)
        self.assertEqual(["Lembrete: tirar a pizza."], self.said)

    def test_survives_a_restart_and_says_late_ones_at_start(self) -> None:
        SetReminderAction(self.store, lambda: self.now).execute(
            Command("set_reminder", target="60:ligar pro joao")
        )
        self.now += 3600  # Minerva was closed meanwhile

        ReminderClock(SqliteReminders(self.path), self.said.append, lambda: self.now).fire_due()

        self.assertEqual(["Lembrete: ligar pro joao."], self.said)

    def test_lists_and_cancels_only_after_a_yes(self) -> None:
        add = SetReminderAction(self.store, lambda: self.now)
        add.execute(Command("set_reminder", target="600:tirar a pizza"))
        add.execute(Command("set_reminder", target="120:"))
        listed = ListRemindersAction(self.store, lambda: self.now).execute(
            Command("list_reminders")
        )
        no, yes = FixedConfirmer(False), FixedConfirmer(True)

        CancelReminderAction(self.store, ConfirmationGate(no)).execute(
            Command("cancel_reminder", target="pizza")
        )
        kept = len(self.store.pending())
        CancelReminderAction(self.store, ConfirmationGate(yes)).execute(
            Command("cancel_reminder", target="*")
        )

        self.assertEqual(
            "Você tem 2: timer em 2 minutos; tirar a pizza em 10 minutos.", listed.detail
        )
        self.assertEqual(["cancelar o lembrete de tirar a pizza?"], no.questions)
        self.assertEqual(2, kept)
        self.assertEqual([], self.store.pending())

    def test_refuses_times_it_cannot_keep(self) -> None:
        action = SetReminderAction(self.store)
        for target in ("0:x", "abc:x", "999999:x", ""):
            with self.subTest(target=target):
                result = action.execute(Command("set_reminder", target=target))
                self.assertEqual("failed", result.status)
