import unittest

from minerva_agent.domain.phrase import normalize_phrase
from minerva_agent.domain.search_edit import edit_query

QUERY = "cfg no cs2 em 2026"


def edit(phrase: str, query: str = QUERY) -> str | None:
    return edit_query(query, normalize_phrase(phrase))


class EditQueryTest(unittest.TestCase):
    def test_a_new_year_or_number_replaces_the_old_one(self) -> None:
        for phrase in (
            "agora edita essa mesma pesquisa para trocar para 2025",
            "muda pra 2025",
            "troca o ano para 2025",
            "agora em 2025",
            "troca 2026 por 2025",
        ):
            with self.subTest(phrase):
                self.assertEqual("cfg no cs2 em 2025", edit(phrase))

    def test_a_word_is_swapped_for_another(self) -> None:
        self.assertEqual("config no cs2 em 2026", edit("troca cfg por config"))
        self.assertEqual("cfg no valorant em 2026", edit("muda cs2 para valorant"))

    def test_a_term_is_added_or_dropped(self) -> None:
        self.assertEqual("cfg no cs2 em 2026 pro players", edit("adiciona pro players"))
        self.assertEqual("cfg no cs2 em 2026 sensibilidade", edit("coloca também sensibilidade"))
        self.assertEqual("cfg no cs2", edit("tira em 2026"))
        self.assertEqual("cfg no cs2 em", edit("sem 2026"))

    def test_edits_that_do_not_fit_the_search_are_left_alone(self) -> None:
        for phrase in (
            "tira o avatar",
            "troca o avatar pro ultron",
            "agora em inglês",
            "não, mas do CS2",
            "abre o chrome",
            "muda pra 2026",
            "coloca o volume em 75%",
            "muda o volume pra 30",
            "troca o avatar pro 2",
            "adiciona um lembrete pra amanhã",
            "adiciona cs2",
            "abre o chrome sem cs2",
        ):
            with self.subTest(phrase):
                self.assertIsNone(edit(phrase))

    def test_with_several_numbers_only_a_clear_match_is_swapped(self) -> None:
        self.assertEqual("top 10 de 2025", edit("muda pra 2025", "top 10 de 2026"))
        self.assertIsNone(edit("muda pra 2025", "2024 vs 2026"))
