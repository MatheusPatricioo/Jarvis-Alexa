"""Base battery: what already worked before the areas, and the bugs from the log."""

import unittest

from tests.battery.harness import assert_not_silent, build_voice_path


class BaseBatteryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.path = build_voice_path()

    def test_open_known_app_without_ai(self) -> None:
        outcome = self.path.say("abre o Chrome")

        self.assertEqual("done", outcome.result.status if outcome else None)
        self.assertEqual(["C:/chrome.exe"], self.path.launcher.launched_paths)
        self.assertFalse(self.path.asked_ai)

    def test_open_spoken_site_without_ai(self) -> None:
        self.path.say("abre o site youtube ponto com")

        self.assertEqual(["https://youtube.com"], self.path.urls.opened_urls)

    def test_lock_the_computer(self) -> None:
        self.path.say("bloqueia o computador")

        self.assertEqual(1, self.path.locker.lock_count)

    def test_not_understood_is_shown_never_silent(self) -> None:
        outcome = self.path.say("faz um bolo de chocolate")

        assert_not_silent(outcome, self.path.notices)
        self.assertTrue(self.path.notices.messages[0].startswith("Não consegui"))

    def test_ai_down_is_shown_never_silent(self) -> None:
        outcome = self.path.say("coloca uma música calma", model_reply=None)

        assert_not_silent(outcome, self.path.notices)

    def test_wake_word_alone_then_command_in_the_next_clip(self) -> None:
        """The bug from the log: "Minerva" ... pause ... "abra o Chrome" arrived as two clips."""
        self.assertIsNone(self.path.use_case.execute("Minerva.", "pc-mic-1"))

        outcome = self.path.use_case.execute("Abra o Chrome.", "pc-mic-1")

        self.assertEqual("done", outcome.result.status if outcome else None)

    def test_without_wake_word_nothing_runs(self) -> None:
        self.assertIsNone(self.path.use_case.execute("abra o chrome", "pc-mic-1"))
        self.assertEqual([], self.path.launcher.launched_paths)
