"""Barge-in, the light wake check, speech by sentence and game mode on the avatar."""

import unittest

from jarvis_agent.application.avatar_hub import AvatarHub
from jarvis_agent.application.barge_in import BargeIn
from jarvis_agent.application.echo_guard import EchoGuard
from jarvis_agent.application.process_utterance import says_jarvis
from jarvis_agent.application.voice_output import sentences
from jarvis_agent.domain.audio_clip import AudioClip
from jarvis_agent.domain.errors import TranscriptionError
from jarvis_agent.domain.heard_text import is_barge_in, is_hallucination
from jarvis_agent.infrastructure.wake_gated_transcriber import WakeGatedTranscriber

CLIP = AudioClip(b"\0\0" * 1600, "pc-mic")


class Heard:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def transcribe(self, clip: AudioClip) -> str:
        self.calls += 1
        return self.text


class Voice:
    def __init__(self, said: list[str]) -> None:
        self.said = said
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True

    def recently_said(self) -> list[str]:
        return self.said


class HeardTextTest(unittest.TestCase):
    def test_the_owner_talking_over_jarvis_is_a_barge_in(self) -> None:
        said = ["Amanhã em BH faz 28 graus com sol."]

        self.assertTrue(is_barge_in("abre o spotify agora por favor", said))
        self.assertFalse(is_barge_in("amanhã em BH faz 28 graus", said))  # his own echo
        self.assertFalse(is_barge_in("hã ok", said))  # too short to trust

    def test_whisper_inventions_are_not_requests(self) -> None:
        self.assertTrue(is_hallucination("Obrigado por assistir!"))
        self.assertTrue(is_hallucination("Legendas pela comunidade Amara.org"))
        self.assertFalse(is_hallucination("obrigado, Jarvis, abre o chrome"))

    def test_speech_splits_into_sentences(self) -> None:
        self.assertEqual(["Pronto.", "Abri o Chrome!"], sentences("Pronto. Abri o Chrome!"))
        self.assertEqual([], sentences("   "))


class BargeInTest(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 0.0
        self.guard = EchoGuard(silence_s=0.4, tail_s=0.0, clock=lambda: self.now)
        self.guard.start()  # Jarvis is speaking: the guard drops clips
        self.now = 5.0
        self.voice = Voice(["Agora são dez horas."])

    def barge_in(self, heard: str) -> BargeIn:
        return BargeIn(self.guard, Heard(heard), self.voice, says_jarvis)

    def test_saying_jarvis_stops_him_and_keeps_the_clip(self) -> None:
        self.assertTrue(self.barge_in("jarvis para").keep(CLIP))
        self.assertTrue(self.voice.stopped)

    def test_his_own_voice_is_dropped(self) -> None:
        self.assertFalse(self.barge_in("agora são dez horas").keep(CLIP))
        self.assertFalse(self.voice.stopped)

    def test_a_clip_while_silent_is_kept_without_transcribing(self) -> None:
        self.guard.stop()
        self.now = 60.0  # a clip long after he stopped speaking
        heard = Heard("qualquer coisa")

        self.assertTrue(BargeIn(self.guard, heard, self.voice, says_jarvis).keep(CLIP))
        self.assertEqual(0, heard.calls)

    def test_talking_over_him_stops_him_mid_phrase_and_keeps_that_phrase(self) -> None:
        barge_in = self.barge_in("espera abre o spotify")

        self.assertTrue(barge_in.interrupt(CLIP))
        self.assertTrue(self.voice.stopped)
        self.assertFalse(barge_in.interrupt(CLIP))  # once per phrase: the clip is not cut again
        self.assertTrue(barge_in.keep(CLIP))  # the whole phrase is answered, though it overlaps him

    def test_his_own_voice_does_not_interrupt(self) -> None:
        self.assertFalse(self.barge_in("agora são dez horas").interrupt(CLIP))
        self.assertFalse(self.voice.stopped)

    def test_nothing_to_interrupt_while_silent(self) -> None:
        self.guard.stop()
        self.now = 60.0
        heard = Heard("espera abre o spotify")

        self.assertFalse(BargeIn(self.guard, heard, self.voice, says_jarvis).interrupt(CLIP))
        self.assertEqual(0, heard.calls)


class WakeGateTest(unittest.TestCase):
    def test_the_big_model_runs_only_for_jarvis(self) -> None:
        full = Heard("Jarvis, abre o Chrome")
        gate = WakeGatedTranscriber(Heard("e aí, tudo bem?"), full, lambda: False, says_jarvis)

        self.assertEqual("", gate.transcribe(CLIP))
        self.assertEqual(0, full.calls)

        gate = WakeGatedTranscriber(Heard("jarbas abre o chrome"), full, lambda: False, says_jarvis)
        self.assertEqual("Jarvis, abre o Chrome", gate.transcribe(CLIP))

    def test_a_broken_light_model_never_makes_him_deaf(self) -> None:
        class Broken:
            def transcribe(self, clip: AudioClip) -> str:
                raise TranscriptionError("no tiny model")

        gate = WakeGatedTranscriber(
            Broken(), Heard("Jarvis, que horas são?"), lambda: False, says_jarvis
        )

        self.assertEqual("Jarvis, que horas são?", gate.transcribe(CLIP))

    def test_an_open_conversation_skips_the_light_check(self) -> None:
        light = Heard("")
        gate = WakeGatedTranscriber(light, Heard("e amanhã?"), lambda: True, says_jarvis)

        self.assertEqual("e amanhã?", gate.transcribe(CLIP))
        self.assertEqual(0, light.calls)


class GameModeTest(unittest.TestCase):
    def test_the_frame_says_when_a_game_runs(self) -> None:
        hub = AvatarHub(reply_hold_s=6.0, error_hold_s=5.0)

        hub.set_game_mode(True)
        self.assertTrue(hub.current().game_mode)
        self.assertTrue(hub.current().to_json()["game_mode"])
        hub.set_game_mode(False)
        self.assertFalse(hub.current().game_mode)


if __name__ == "__main__":
    unittest.main()
