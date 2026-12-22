import unittest

from minerva_agent.domain.redaction import HIDDEN, redact


class RedactTest(unittest.TestCase):
    def test_hides_secrets_before_they_leave_the_pc(self) -> None:
        cases = {
            "minha senha: Abc12345!": "Abc12345!",
            "api key sk-abcdefghijklmnopqrstuvwx": "sk-abcdefghijklmnopqrstuvwx",
            "token ghp_abcdefghijklmnopqrstuvwxyz0123456789": "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
            "cartão 4111 1111 1111 1111": "4111 1111 1111 1111",
        }
        for text, secret in cases.items():
            with self.subTest(text=text):
                hidden = redact(text)
                self.assertNotIn(secret, hidden)
                self.assertIn(HIDDEN, hidden)

    def test_hides_values_of_secret_environment_variables(self) -> None:
        hidden = redact("usa abcdef123456 aqui", {"OPENROUTER_API_KEY": "abcdef123456"})

        self.assertNotIn("abcdef123456", hidden)

    def test_keeps_ordinary_text(self) -> None:
        text = "abre o Spotify e toca Coldplay às 21h, número 1234 5678"

        self.assertEqual(text, redact(text, {"PATH": "C:/Windows"}))
