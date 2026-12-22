import unittest

from minerva_agent.domain.text_search import rank_chunks, search_terms


class TextSearchTest(unittest.TestCase):
    def test_terms_skip_short_and_filler_words(self) -> None:
        self.assertEqual(
            {"etapa", "jarvis", "alexa"}, search_terms("Em que etapa está o jarvis-alexa?")
        )

    def test_ranks_by_shared_terms_and_drops_unrelated_chunks(self) -> None:
        chunks = ["avatar na tela do jarvis", "receita de bolo", "modo piloto do jarvis no mouse"]

        self.assertEqual(
            ["modo piloto do jarvis no mouse", "avatar na tela do jarvis"],
            rank_chunks("como anda o piloto do jarvis", chunks, 5),
        )
        self.assertEqual([], rank_chunks("futebol", chunks, 5))
