import unittest

from minerva_agent.application.manual_activation import ManualActivation


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


class ManualActivationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = Clock()
        self.activation = ManualActivation(window_s=10, clock=self.clock)

    def test_lets_one_phrase_through_after_the_hotkey(self) -> None:
        self.assertFalse(self.activation.consume())
        self.activation.arm()
        self.clock.now = 9.9
        self.assertTrue(self.activation.consume())
        self.assertFalse(self.activation.consume())

    def test_runs_out_when_nothing_is_said(self) -> None:
        self.activation.arm()
        self.clock.now = 5
        self.assertFalse(self.activation.take_expired())
        self.clock.now = 10
        self.assertTrue(self.activation.take_expired())
        self.assertFalse(self.activation.take_expired())
        self.assertFalse(self.activation.consume())
