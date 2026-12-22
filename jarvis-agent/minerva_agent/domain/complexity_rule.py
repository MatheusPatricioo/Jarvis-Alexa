from dataclasses import dataclass

from minerva_agent.domain.phrase import normalize_phrase


@dataclass(frozen=True)
class ComplexityRule:
    """Decides when a request is "complex" and should go to the complex model order.

    Any one criterion is enough: the task kind is listed, the phrase is long, or it has a
    keyword. Keywords are matched as whole words, accents and case ignored.
    """

    complex_tasks: frozenset[str] = frozenset()
    min_words: int = 0
    """0 turns the length criterion off."""
    keywords: tuple[str, ...] = ()

    def is_complex(self, task: str, request: str) -> bool:
        if task in self.complex_tasks:
            return True
        phrase = normalize_phrase(request)
        if self.min_words and len(phrase.split()) >= self.min_words:
            return True
        padded = f" {phrase} "
        return any(f" {normalize_phrase(keyword)} " in padded for keyword in self.keywords)
