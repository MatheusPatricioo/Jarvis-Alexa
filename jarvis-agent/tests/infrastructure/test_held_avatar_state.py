import unittest

from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.infrastructure.held_avatar_state import HeldAvatarState


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class HeldAvatarStateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.avatar = HeldAvatarState(speaking_hold_s=3.0, clock=self.clock)

    def test_starts_idle_and_shows_the_latest_state(self) -> None:
        self.assertEqual(AvatarState.IDLE, self.avatar.current())
        self.avatar.show(AvatarState.LISTENING)
        self.avatar.show(AvatarState.THINKING)
        self.assertEqual(AvatarState.THINKING, self.avatar.current())

    def test_keeps_a_reply_on_screen_before_going_idle(self) -> None:
        self.avatar.show(AvatarState.SPEAKING)
        self.avatar.show(AvatarState.IDLE)
        self.clock.now = 2.9
        self.assertEqual(AvatarState.SPEAKING, self.avatar.current())
        self.clock.now = 3.0
        self.assertEqual(AvatarState.IDLE, self.avatar.current())

    def test_new_speech_interrupts_a_reply_at_once(self) -> None:
        self.avatar.show(AvatarState.SPEAKING)
        self.clock.now = 1.0
        self.avatar.show(AvatarState.LISTENING)
        self.assertEqual(AvatarState.LISTENING, self.avatar.current())
