import unittest

import numpy as np

from minerva_agent.domain.speech import SpokenAudio
from minerva_agent.infrastructure.voice_effect import ECHO_TAPS, VoiceEffect

RATE = 24000


def tone(seconds: float) -> bytes:
    t = np.arange(int(RATE * seconds)) / RATE
    return (12000 * np.sin(2 * np.pi * 180 * t)).astype("<i2").tobytes()


class Fixed:
    def __init__(self, pcm: bytes) -> None:
        self.pcm = pcm

    def synthesize(self, text: str) -> SpokenAudio:
        return SpokenAudio(self.pcm, RATE)


class VoiceEffectTest(unittest.TestCase):
    def test_echo_adds_a_tail_and_keeps_the_level_without_clipping(self) -> None:
        dry = tone(1.0)

        wet = VoiceEffect(Fixed(dry), echo=0.5, metal=0.5).synthesize("x")

        samples = np.frombuffer(wet.pcm, dtype="<i2")
        self.assertEqual(len(dry) // 2 + int(ECHO_TAPS[-1][0] * RATE), len(samples))
        self.assertLessEqual(int(np.max(np.abs(samples))), 12000)  # same peak as the voice
        self.assertNotEqual(dry, wet.pcm[: len(dry)])

    def test_metal_alone_keeps_the_length(self) -> None:
        dry = tone(0.5)

        wet = VoiceEffect(Fixed(dry), echo=0.0, metal=0.5).synthesize("x")

        self.assertEqual(len(dry), len(wet.pcm))

    def test_silence_stays_silence(self) -> None:
        silent = bytes(RATE)

        self.assertEqual(silent, VoiceEffect(Fixed(silent), 0.5, 0.5).synthesize("x").pcm)
