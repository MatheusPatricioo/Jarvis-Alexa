import unittest
from collections.abc import Callable

from minerva_agent.application.echo_guard import EchoGuard
from minerva_agent.application.voice_output import VoiceOutput
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.domain.errors import SpeechError
from minerva_agent.domain.speech import SpokenAudio


class Notes:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def notify(self, message: str) -> None:
        self.messages.append(message)


class Speech:
    def __init__(self, fail: bool = False) -> None:
        self.texts: list[str] = []
        self.fail = fail

    def synthesize(self, text: str) -> SpokenAudio:
        if self.fail:
            raise SpeechError("no voice")
        self.texts.append(text)
        return SpokenAudio(b"\0\0" * 100, 22_050)


class Player:
    def __init__(self, guard: EchoGuard) -> None:
        self.guard = guard
        self.speaking_while_playing: list[bool] = []
        self.stops = 0
        self.on_play: Callable[[], None] = lambda: None

    def play(self, audio: SpokenAudio, on_level: Callable[[float], None]) -> None:
        self.speaking_while_playing.append(self.guard.speaking)
        on_level(0.7)
        self.on_play()

    def stop(self) -> None:
        self.stops += 1


class Avatar:
    def __init__(self) -> None:
        self.events: list[object] = []

    def show(self, state: AvatarState) -> None:
        self.events.append(state)

    def level(self, amplitude: float) -> None:
        self.events.append(amplitude)


class VoiceOutputTest(unittest.TestCase):
    def setUp(self) -> None:
        self.notes = Notes()
        self.speech = Speech()
        self.guard = EchoGuard(silence_s=0.4, tail_s=0.0)
        self.player = Player(self.guard)
        self.avatar = Avatar()

    def output(self) -> VoiceOutput:
        return VoiceOutput(
            self.notes, self.speech, self.player, self.guard, self.avatar, max_chars=400
        )

    def test_shows_and_speaks_the_notice_with_the_orb_pulsing(self) -> None:
        self.output().notify("**confirma?** fechar o chrome")

        self.assertEqual(["**confirma?** fechar o chrome"], self.notes.messages)
        self.assertEqual(
            ["confirma?", "fechar o chrome"], self.speech.texts
        )  # sentence by sentence
        self.assertEqual([AvatarState.SPEAKING, 0.7, 0.0] * 2, self.avatar.events)

    def test_stop_drops_the_rest_of_the_reply(self) -> None:
        output = self.output()
        self.player.on_play = output.stop  # the owner talks over the first sentence

        output.say("Primeira frase. Segunda frase. Terceira.")

        self.assertEqual(1, len(self.player.speaking_while_playing))
        self.assertEqual(1, self.player.stops)
        self.assertEqual(["Primeira frase."], output.recently_said())

    def test_the_microphones_are_ignored_only_while_he_speaks(self) -> None:
        self.output().say("oi")

        self.assertEqual([True], self.player.speaking_while_playing)
        self.assertFalse(self.guard.speaking)

    def test_a_broken_voice_still_shows_the_text(self) -> None:
        self.speech.fail = True

        self.output().notify("não consegui")

        self.assertEqual(["não consegui"], self.notes.messages)
        self.assertEqual([], self.player.speaking_while_playing)

    def test_nothing_to_say_plays_nothing(self) -> None:
        self.output().say("```")

        self.assertEqual([], self.speech.texts)


if __name__ == "__main__":
    unittest.main()
