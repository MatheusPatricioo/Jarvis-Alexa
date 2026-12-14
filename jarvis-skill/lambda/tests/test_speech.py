import unittest

from jarvis_skill.presentation.speech import to_ssml


class ToSsmlTest(unittest.TestCase):
    def test_wraps_the_text_in_the_chosen_voice(self) -> None:
        ssml = to_ssml("Oi", "Ricardo")

        self.assertEqual('<speak><voice name="Ricardo">Oi</voice></speak>', ssml)

    def test_escapes_characters_that_would_break_the_ssml(self) -> None:
        ssml = to_ssml("A & B <c>", "Ricardo")

        self.assertIn("A &amp; B &lt;c&gt;", ssml)
