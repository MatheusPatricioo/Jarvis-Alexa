import unittest

from minerva_agent.infrastructure.user_stop_switch import UserStopSwitch


class FakeInput:
    def __init__(self) -> None:
        self.cursor = (100, 100)
        self.escape = False

    def escape_pressed(self) -> bool:
        pressed, self.escape = self.escape, False
        return pressed


class UserStopSwitchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.input = FakeInput()
        self.switch = UserStopSwitch(self.input.escape_pressed, lambda: self.input.cursor)
        self.switch.start()
        self.addCleanup(self.switch.end)

    def test_escape_stops_pilot(self) -> None:
        self.switch.poll_once()
        self.assertFalse(self.switch.stop_requested())
        self.input.escape = True
        self.switch.poll_once()
        self.assertTrue(self.switch.stop_requested())

    def test_taking_the_mouse_back_stops_pilot(self) -> None:
        self.input.cursor = (110, 110)  # a nudge is not a stop
        self.switch.poll_once()
        self.assertFalse(self.switch.stop_requested())
        self.input.cursor = (300, 100)
        self.switch.poll_once()
        self.assertTrue(self.switch.stop_requested())

    def test_pilots_own_moves_and_keys_do_not_count(self) -> None:
        with self.switch.paused():
            self.input.cursor = (900, 500)
            self.input.escape = True
            self.switch.poll_once()
        self.switch.poll_once()
        self.assertFalse(self.switch.stop_requested())
