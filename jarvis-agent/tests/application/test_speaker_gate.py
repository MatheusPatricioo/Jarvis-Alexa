import unittest
from typing import ClassVar

from minerva_agent.application.speaker_gate import SpeakerGate
from minerva_agent.application.voice_enrollment import enroll
from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.domain.errors import SpeakerCheckError
from minerva_agent.domain.voiceprint import Voiceprint

OWNER = AudioClip(b"owner", "pc-mic-1")
VIDEO = AudioClip(b"video", "pc-mic-1")
SHORT = AudioClip(b"", "phone")


class FakeEmbedder:
    """Maps each clip's bytes to a fixed embedding, like a voice would."""

    model = "speaker.onnx"
    embeddings: ClassVar[dict[bytes, list[float]]] = {
        b"owner": [1.0, 0.1],
        b"owner2": [0.9, 0.2],
        b"video": [0.1, 1.0],
    }

    def embed(self, clip: AudioClip) -> list[float]:
        if clip.pcm not in self.embeddings:
            raise SpeakerCheckError("too short")
        return self.embeddings[clip.pcm]


class SpeakerGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.gate = SpeakerGate(FakeEmbedder(), Voiceprint((1.0, 0.0), "speaker.onnx"), 0.8)

    def test_owner_passes_and_another_voice_is_ignored(self) -> None:
        self.assertTrue(self.gate.is_owner(OWNER))
        self.assertFalse(self.gate.is_owner(VIDEO))

    def test_a_clip_that_cannot_be_checked_is_a_no(self) -> None:
        self.assertFalse(self.gate.is_owner(SHORT))

    def test_refuses_a_voiceprint_from_another_model(self) -> None:
        with self.assertRaisesRegex(ValueError, "enroll"):
            SpeakerGate(FakeEmbedder(), Voiceprint((1.0, 0.0), "old.onnx"), 0.8)


class EnrollTest(unittest.TestCase):
    def test_averages_the_samples_and_reports_the_weakest_pair(self) -> None:
        samples = [OWNER, AudioClip(b"owner2", "enroll"), OWNER]

        enrollment = enroll(samples, FakeEmbedder())

        self.assertEqual("speaker.onnx", enrollment.voiceprint.model)
        self.assertGreater(enrollment.voiceprint.similarity([1.0, 0.1]), 0.99)
        self.assertLess(enrollment.lowest_agreement, 1.0)

    def test_needs_at_least_three_samples(self) -> None:
        with self.assertRaises(ValueError):
            enroll([OWNER, OWNER], FakeEmbedder())
