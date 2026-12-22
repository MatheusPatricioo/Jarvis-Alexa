import threading
import unittest

from minerva_agent.areas.session import GOODBYE, SleepAction, sleep_rule
from minerva_agent.domain.command import Command


class SleepTest(unittest.TestCase):
    def test_phrases_that_put_him_to_sleep(self) -> None:
        for phrase in ("dormir", "vai dormir", "pode dormir", "hora de dormir", "se desliga"):
            with self.subTest(phrase=phrase):
                self.assertEqual(Command("sleep"), sleep_rule(phrase))
        for phrase in ("desliga o computador", "dormir cedo hoje", "fecha o chrome"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(sleep_rule(phrase))

    def test_says_goodbye_then_quits(self) -> None:
        quit_called = threading.Event()

        result = SleepAction(quit_called.set, delay_s=0.01).execute(Command("sleep"))

        self.assertEqual(GOODBYE, result.detail)
        self.assertTrue(result.shown)
        self.assertTrue(quit_called.wait(1.0))


if __name__ == "__main__":
    unittest.main()
