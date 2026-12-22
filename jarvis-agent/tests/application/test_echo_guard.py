import unittest

from minerva_agent.application.echo_guard import BYTES_PER_SECOND, EchoGuard
from minerva_agent.domain.audio_clip import AudioClip


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def clip(seconds: float) -> AudioClip:
    return AudioClip(b"\0" * int(seconds * BYTES_PER_SECOND), "pc-mic-1")


class EchoGuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = Clock()
        self.guard = EchoGuard(silence_s=0.4, tail_s=0.3, pre_roll_s=0.3, clock=self.clock)

    def test_keeps_everything_before_minerva_ever_spoke(self) -> None:
        self.assertTrue(self.guard.keep(clip(2.0)))
        self.assertFalse(self.guard.speaking)

    def test_drops_a_clip_heard_while_speaking(self) -> None:
        self.guard.start()
        self.clock.now += 2.0

        self.assertTrue(self.guard.speaking)
        self.assertFalse(self.guard.keep(clip(1.0)))

    def test_drops_his_own_voice_that_arrives_after_he_stops(self) -> None:
        self.guard.start()
        self.clock.now += 3.0
        self.guard.stop()
        self.clock.now += 0.5  # the segmenter waits for the silence that ends the phrase

        self.assertFalse(self.guard.keep(clip(3.0)))

    def test_keeps_a_yes_said_after_the_question(self) -> None:
        self.guard.start()
        self.clock.now += 1.5
        self.guard.stop()
        self.clock.now += 0.6 + 0.5 + 0.4  # pause, "sim", closing silence

        self.assertFalse(self.guard.speaking)
        # The clip holds the pre-roll, the "sim" and the closing silence.
        self.assertTrue(self.guard.keep(clip(0.3 + 0.5 + 0.4)))

    def test_the_room_echo_still_counts_as_speaking(self) -> None:
        self.guard.start()
        self.clock.now += 1.0
        self.guard.stop()
        self.clock.now += 0.2

        self.assertTrue(self.guard.speaking)


if __name__ == "__main__":
    unittest.main()
