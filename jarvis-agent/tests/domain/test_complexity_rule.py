import unittest

from minerva_agent.domain.complexity_rule import ComplexityRule


class ComplexityRuleTest(unittest.TestCase):
    def test_short_phrase_without_keywords_is_simple(self) -> None:
        rule = ComplexityRule(min_words=5, keywords=("passo a passo",))

        self.assertFalse(rule.is_complex("free_text", "abre o YouTube"))

    def test_listed_task_is_always_complex(self) -> None:
        rule = ComplexityRule(complex_tasks=frozenset({"pilot"}))

        self.assertTrue(rule.is_complex("pilot", "abre"))

    def test_long_phrase_is_complex(self) -> None:
        rule = ComplexityRule(min_words=4)

        self.assertTrue(rule.is_complex("free_text", "abre o site do banco"))

    def test_zero_words_turns_length_off(self) -> None:
        self.assertFalse(ComplexityRule(min_words=0).is_complex("free_text", "a " * 50))

    def test_keyword_matches_whole_words_ignoring_accents_and_case(self) -> None:
        rule = ComplexityRule(keywords=("Análise",))

        self.assertTrue(rule.is_complex("free_text", "faz uma analise disso"))
        self.assertFalse(rule.is_complex("free_text", "faz umas analises disso"))
