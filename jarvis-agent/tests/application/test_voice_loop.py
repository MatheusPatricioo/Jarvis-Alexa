import unittest

from jarvis_agent.application.action_registry import ActionRegistry
from jarvis_agent.application.process_utterance import ProcessUtteranceUseCase
from jarvis_agent.application.voice_loop import VoiceLoop
from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.audio_clip import AudioClip
from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.domain.errors import TranscriptionError
from tests.fakes import FixedResultAction, RecordingAvatar


class ScriptedSpeechToText:
    """Returns one scripted text per clip; a None entry fails like a broken GPU call."""

    def __init__(self, texts: list[str | None]) -> None:
        self._texts = iter(texts)

    def transcribe(self, clip: AudioClip) -> str:
        text = next(self._texts)
        if text is None:
            raise TranscriptionError("CUDA out of memory")
        return text


class NoMatch:
    def match(self, phrase: str) -> None:
        return None


class VoiceLoopTest(unittest.TestCase):
    def test_keeps_listening_after_a_failed_transcription(self) -> None:
        free_text = FixedResultAction("free_text", ActionResult.done("ok"))
        avatar = RecordingAvatar()
        process = ProcessUtteranceUseCase(
            "jarvis", NoMatch(), ActionRegistry([free_text]), [], avatar
        )
        clips = [AudioClip(b"\x00\x00", "phone")] * 3
        speech = ScriptedSpeechToText([None, "", "jarvis que horas sao"])

        VoiceLoop(clips, speech, process, avatar).run()

        self.assertEqual(["que horas sao"], [c.text for c in free_text.received_commands])
        idle, thinking, speaking = AvatarState.IDLE, AvatarState.THINKING, AvatarState.SPEAKING
        self.assertEqual([idle, idle, thinking, speaking, idle], avatar.states)

    def test_another_voice_saying_the_wake_word_is_ignored(self) -> None:
        from jarvis_agent.application.speaker_gate import SpeakerGate
        from jarvis_agent.domain.voiceprint import Voiceprint
        from tests.application.test_speaker_gate import FakeEmbedder

        free_text = FixedResultAction("free_text", ActionResult.done("ok"))
        avatar = RecordingAvatar()
        process = ProcessUtteranceUseCase(
            "jarvis", NoMatch(), ActionRegistry([free_text]), [], avatar
        )
        gate = SpeakerGate(FakeEmbedder(), Voiceprint((1.0, 0.0), "speaker.onnx"), 0.8)
        clips = [AudioClip(b"video", "pc-mic-1"), AudioClip(b"owner", "pc-mic-1")]
        speech = ScriptedSpeechToText(["jarvis apaga tudo", "jarvis abre o chrome"])

        VoiceLoop(clips, speech, process, avatar, gate).run()

        self.assertEqual(["abre o chrome"], [c.text for c in free_text.received_commands])
