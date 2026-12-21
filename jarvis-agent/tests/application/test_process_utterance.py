import unittest

from jarvis_agent.application.action_registry import ActionRegistry
from jarvis_agent.application.process_utterance import ProcessUtteranceUseCase
from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.domain.command import Command
from tests.fakes import FixedResultAction, RecordingAvatar, RecordingOutcomeListener


class FixedMatcher:
    def __init__(self, known: dict[str, Command]) -> None:
        self._known = known

    def match(self, phrase: str) -> Command | None:
        return self._known.get(phrase)


class ProcessUtteranceUseCaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.open_app = FixedResultAction("open_app", ActionResult.done("opened chrome"))
        self.free_text = FixedResultAction("free_text", ActionResult.done("asked Claude"))
        self.listener = RecordingOutcomeListener()
        self.avatar = RecordingAvatar()
        self.use_case = ProcessUtteranceUseCase(
            wake_word="Jarvis",
            matcher=FixedMatcher({"abre o chrome": Command("open_app", target="chrome")}),
            action_registry=ActionRegistry([self.open_app, self.free_text]),
            listeners=[self.listener],
            avatar=self.avatar,
        )

    def test_known_phrase_runs_directly_without_model(self) -> None:
        outcome = self.use_case.execute("Jarvis, abre o Chrome.", "phone")

        self.assertEqual(
            [Command("open_app", target="chrome", request_id="voice:phone")],
            self.open_app.received_commands,
        )
        self.assertEqual([], self.free_text.received_commands)
        self.assertIsNotNone(outcome)
        self.assertEqual([outcome], self.listener.outcomes)

    def test_unknown_phrase_goes_to_free_text(self) -> None:
        self.use_case.execute("Jarvis, coloca uma música calma", "pc-mic-1")

        self.assertEqual(
            [Command("free_text", request_id="voice:pc-mic-1", text="coloca uma musica calma")],
            self.free_text.received_commands,
        )

    def test_ignores_speech_without_wake_word(self) -> None:
        for heard in ("abre o chrome", "o jarvis abre o chrome", "Jarvis", ""):
            with self.subTest(heard=heard):
                self.assertIsNone(self.use_case.execute(heard, "phone"))

        self.assertEqual([], self.open_app.received_commands)
        self.assertEqual([], self.free_text.received_commands)
        self.assertEqual([], self.listener.outcomes)

    def test_avatar_thinks_then_speaks_when_addressed(self) -> None:
        self.use_case.execute("Jarvis, abre o Chrome.", "phone")

        self.assertEqual([AvatarState.THINKING, AvatarState.SPEAKING], self.avatar.states)

    def test_avatar_is_left_alone_when_not_addressed(self) -> None:
        self.use_case.execute("abre o chrome", "phone")

        self.assertEqual([], self.avatar.states)
