import unittest
from collections.abc import Callable

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.manual_activation import ManualActivation
from minerva_agent.application.process_utterance import ProcessUtteranceUseCase
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.domain.command import Command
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
        self.activation = ManualActivation()
        self.use_case = ProcessUtteranceUseCase(
            wake_word="Minerva",
            matcher=FixedMatcher({"abre o chrome": Command("open_app", target="chrome")}),
            action_registry=ActionRegistry([self.open_app, self.free_text]),
            listeners=[self.listener],
            avatar=self.avatar,
            manual_activation=self.activation,
        )

    def test_known_phrase_runs_directly_without_model(self) -> None:
        outcome = self.use_case.execute("Minerva, abre o Chrome.", "phone")

        self.assertEqual(
            [Command("open_app", target="chrome", request_id="voice:phone")],
            self.open_app.received_commands,
        )
        self.assertEqual([], self.free_text.received_commands)
        self.assertIsNotNone(outcome)
        self.assertEqual([outcome], self.listener.outcomes)

    def test_unknown_phrase_goes_to_free_text(self) -> None:
        self.use_case.execute("Minerva, coloca uma música calma", "pc-mic-1")

        self.assertEqual(
            [Command("free_text", request_id="voice:pc-mic-1", text="coloca uma musica calma")],
            self.free_text.received_commands,
        )

    def test_ignores_speech_without_wake_word(self) -> None:
        for heard in ("abre o chrome", "a minerva abre o chrome", "Minerva", ""):
            with self.subTest(heard=heard):
                self.assertIsNone(self.use_case.execute(heard, "phone"))

        self.assertEqual([], self.open_app.received_commands)
        self.assertEqual([], self.free_text.received_commands)
        self.assertEqual([], self.listener.outcomes)

    def test_waking_him_up_opens_the_window_for_the_next_phrase(self) -> None:
        # The demo: "Minerva, acorda" went to the AI (77 s) and the command after it,
        # said without "Minerva", was ignored.
        for wake_up in ("Minerva, acorda!", "Acorda, Minerva.", "Minerva, tá aí?", "Bom dia, Minerva",
                        "Minerva, tá ligada?"):
            with self.subTest(wake_up=wake_up):
                self.assertIsNone(self.use_case.execute(wake_up, "pc-mic-1"))
                outcome = self.use_case.execute("Abre o Chrome.", "pc-mic-1")

                self.assertIsNotNone(outcome)
        self.assertEqual(5, len(self.open_app.received_commands))
        self.assertEqual([], self.free_text.received_commands)

    def test_asked_if_he_is_listening_he_answers_without_any_model(self) -> None:
        # Live, with CS2 on the GPU, the local model took 24 s to fail on this.
        self.use_case.execute("Acorda Minerva", "pc-mic-1")
        self.use_case.execute("Você tá me escutando?", "pc-mic-1")
        self.use_case.execute("Abre o Chrome.", "pc-mic-1")

        self.assertEqual([], self.free_text.received_commands)
        self.assertEqual(1, len(self.open_app.received_commands))
        replies = [o.result.detail for o in self.listener.outcomes if o.action == "answer"]
        self.assertEqual(["Estou ouvindo, senhor.", "Estou ouvindo, senhor."], replies)

    def test_a_bare_minerva_stays_silent(self) -> None:
        self.use_case.execute("Minerva...", "pc-mic-1")

        self.assertEqual([], self.listener.outcomes)

    def test_a_complaint_after_a_failure_is_not_a_correction(self) -> None:
        self.free_text._result = ActionResult.failed("não sei fazer isso ainda")
        self.use_case.execute("Minerva, faz uma coisa estranha", "pc-mic-1")

        outcome = self.use_case.execute("mas eu não te pedi nada", "pc-mic-1")

        self.assertIsNone(outcome)
        self.assertEqual(1, len(self.free_text.received_commands))

    def test_minerva_at_the_end_of_the_phrase_counts(self) -> None:
        self.use_case.execute("Abre o Chrome, Minerva?", "pc-mic-1")

        self.assertEqual(1, len(self.open_app.received_commands))

    def test_after_an_answer_the_next_phrase_needs_no_wake_word(self) -> None:
        self.use_case.execute("Minerva, abre o Chrome", "pc-mic-1")
        self.use_case.execute("abre o chrome", "pc-mic-1")

        self.assertEqual(2, len(self.open_app.received_commands))

    def test_nenerva_is_how_whisper_heard_minerva(self) -> None:
        self.use_case.execute("Nenerva, abre o Chrome", "pc-mic-1")

        self.assertEqual(1, len(self.open_app.received_commands))

    def test_whisper_misspellings_of_minerva_still_wake_her(self) -> None:
        self.use_case.execute("Meneva, abre o Chrome", "pc-mic-1")

        self.assertEqual(1, len(self.open_app.received_commands))

    def test_em_minerva_is_how_whisper_heard_ei_minerva(self) -> None:
        self.use_case.execute("em Minerva abre o Chrome", "pc-mic-1")

        self.assertEqual(1, len(self.open_app.received_commands))

    def test_minha_irma_does_not_wake_her(self) -> None:
        self.use_case.execute("minha irmã abre o Chrome", "pc-mic-1")

        self.assertEqual(0, len(self.open_app.received_commands))

    def test_a_command_after_acorda_minerva_runs_at_once(self) -> None:
        self.use_case.execute("Acorda Minerva, abre o Chrome", "pc-mic-1")

        self.assertEqual(1, len(self.open_app.received_commands))

    def test_avatar_shows_the_phrase_and_the_known_action_running(self) -> None:
        self.use_case.execute("Minerva, abre o Chrome.", "phone")

        self.assertEqual(["Minerva, abre o Chrome."], self.avatar.heard_texts)
        self.assertEqual(["open_app"], self.avatar.actions)
        self.assertEqual([AvatarState.EXECUTING, AvatarState.SPEAKING], self.avatar.states)

    def test_avatar_thinks_when_the_ai_must_decide(self) -> None:
        self.use_case.execute("Minerva, que tal um filme hoje", "phone")

        self.assertEqual([AvatarState.THINKING, AvatarState.SPEAKING], self.avatar.states)

    def test_avatar_is_left_alone_when_not_addressed(self) -> None:
        self.use_case.execute("abre o chrome", "phone")

        self.assertEqual([], self.avatar.states)

    def test_known_command_without_wake_word_tells_the_owner_how_to_ask(self) -> None:
        self.use_case.execute("Abre o Chrome.", "pc-mic-1")
        self.use_case.execute("hoje vai chover", "pc-mic-1")

        self.assertEqual([], self.open_app.received_commands)
        self.assertEqual(
            ['Diga "Minerva" antes do comando: Abre o Chrome.'], self.avatar.heard_texts
        )

    def test_a_short_interjection_may_come_before_the_wake_word(self) -> None:
        self.use_case.execute("Ei, Minerva, abre o Chrome.", "pc-mic-1")
        self.use_case.execute("A Minerva abre o Chrome.", "pc-mic-1")

        self.assertEqual(1, len(self.open_app.received_commands))

    def test_hotkey_makes_the_wake_word_optional(self) -> None:
        self.activation.arm()
        self.use_case.execute("abre o Chrome", "pc-mic-1")

        self.assertEqual(1, len(self.open_app.received_commands))

    def test_hotkey_still_strips_a_spoken_wake_word(self) -> None:
        self.activation.arm()
        self.use_case.execute("Minerva, abre o Chrome", "pc-mic-1")

        self.assertEqual("open_app", self.open_app.received_commands[0].action)


class CorrectionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 100.0
        self.free_text = FixedResultAction("free_text", ActionResult.done("opened search cfg"))
        self.use_case = ProcessUtteranceUseCase(
            "minerva",
            FixedMatcher({}),
            ActionRegistry([self.free_text]),
            [],
            RecordingAvatar(),
            manual_activation=ManualActivation(clock=lambda: self.now),
            clock=lambda: self.now,
        )
        self.use_case.execute("Minerva, no YouTube pesquise um vídeo sobre CFG.", "pc-mic-1")

    def test_a_correction_right_after_goes_to_the_ai_with_the_request_it_fixes(self) -> None:
        self.now += 10
        outcome = self.use_case.execute(
            "Não, Minerva, não só CFG, tem que ser CFG do CS2.", "pc-mic-1"
        )

        self.assertIsNotNone(outcome)
        text = self.free_text.received_commands[-1].text or ""
        self.assertIn("no youtube pesquise um video sobre cfg", text)
        self.assertIn("opened search cfg", text)
        self.assertIn("tem que ser cfg do cs2", text)

    def test_the_wake_word_is_optional_for_the_correction(self) -> None:
        self.now += 5
        self.assertIsNotNone(self.use_case.execute("É, mas você colocou só skin", "pc-mic-1"))

    def test_too_late_or_not_a_correction_is_ignored_without_the_wake_word(self) -> None:
        self.now += 11  # after the conversation window
        self.assertIsNone(self.use_case.execute("hoje vai chover", "pc-mic-1"))
        self.now += 60
        self.assertIsNone(self.use_case.execute("não, tem que ser CFG do CS2", "pc-mic-1"))
        self.assertEqual(1, len(self.free_text.received_commands))


class SpeakerCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.free_text = FixedResultAction("free_text", ActionResult.done("ok"))
        self.avatar = RecordingAvatar()
        self.use_case = ProcessUtteranceUseCase(
            "minerva", FixedMatcher({}), ActionRegistry([self.free_text]), [], self.avatar
        )
        self.checks = 0

    def owner(self, answer: bool) -> Callable[[], bool]:
        def check() -> bool:
            self.checks += 1
            return answer

        return check

    def test_not_the_owner_runs_nothing_and_leaves_the_avatar_alone(self) -> None:
        self.assertIsNone(
            self.use_case.execute("Minerva, apaga tudo", "pc-mic-1", self.owner(False))
        )
        self.assertEqual([], self.free_text.received_commands)
        self.assertEqual([], self.avatar.states)

    def test_voice_is_only_checked_for_phrases_addressed_to_minerva(self) -> None:
        self.use_case.execute("conversa qualquer na sala", "pc-mic-1", self.owner(True))
        self.assertEqual(0, self.checks)

        self.use_case.execute("Minerva, abre o site g1.com", "pc-mic-1", self.owner(True))
        self.assertEqual(1, self.checks)
        self.assertEqual(1, len(self.free_text.received_commands))
