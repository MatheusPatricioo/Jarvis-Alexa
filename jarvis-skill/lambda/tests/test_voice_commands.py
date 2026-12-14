import unittest

from jarvis_skill.application import voice_replies
from jarvis_skill.application.routines import ARRIVED_HOME
from jarvis_skill.application.voice_commands import VoiceCommands
from jarvis_skill.domain.pc_command import PcCommand
from tests.fakes import FixedRequestIds, RecordingPublisher, UnreachablePublisher


class VoiceCommandsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.publisher = RecordingPublisher()
        self.voice_commands = VoiceCommands(self.publisher, FixedRequestIds())

    def test_open_app_publishes_the_app_as_target(self) -> None:
        self.voice_commands.open_app(" vscode ")

        self.assertEqual(
            [PcCommand("open_app", "req-1", target="vscode")], self.publisher.published_commands
        )

    def test_open_app_confirms_out_loud(self) -> None:
        reply = self.voice_commands.open_app("vscode")

        self.assertEqual("Abrindo no PC.", reply)

    def test_open_app_without_a_name_asks_which_app(self) -> None:
        reply = self.voice_commands.open_app(None)

        self.assertEqual(voice_replies.WHICH_APP, reply)

    def test_open_app_without_a_name_publishes_nothing(self) -> None:
        self.voice_commands.open_app("  ")

        self.assertEqual([], self.publisher.published_commands)

    def test_routine_publishes_its_action(self) -> None:
        self.voice_commands.run_routine(ARRIVED_HOME)

        self.assertEqual([PcCommand("arrived_home", "req-1")], self.publisher.published_commands)

    def test_routine_answers_with_its_confirmation(self) -> None:
        reply = self.voice_commands.run_routine(ARRIVED_HOME)

        self.assertEqual(ARRIVED_HOME.confirmation, reply)

    def test_free_text_publishes_the_phrase(self) -> None:
        self.voice_commands.free_text("abre o youtube")

        self.assertEqual(
            [PcCommand("free_text", "req-1", text="abre o youtube")],
            self.publisher.published_commands,
        )

    def test_free_text_without_a_phrase_asks_what_to_do(self) -> None:
        reply = self.voice_commands.free_text("")

        self.assertEqual(voice_replies.WHAT_TO_DO, reply)


class VoiceCommandsWithUnreachablePcTest(unittest.TestCase):
    def setUp(self) -> None:
        self.voice_commands = VoiceCommands(UnreachablePublisher(), FixedRequestIds())

    def test_open_app_says_the_pc_is_unreachable(self) -> None:
        reply = self.voice_commands.open_app("vscode")

        self.assertEqual(voice_replies.PC_UNREACHABLE, reply)

    def test_routine_says_the_pc_is_unreachable(self) -> None:
        reply = self.voice_commands.run_routine(ARRIVED_HOME)

        self.assertEqual(voice_replies.PC_UNREACHABLE, reply)
