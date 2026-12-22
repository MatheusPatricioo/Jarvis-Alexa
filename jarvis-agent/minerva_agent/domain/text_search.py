"""Plain keyword search for the project questions (the "R" of a small RAG, no embeddings)."""

from collections.abc import Sequence

from minerva_agent.domain.phrase import normalize_phrase

MIN_TERM_LENGTH = 3
# Words that say nothing about which text answers the question.
STOP_WORDS = frozenset(
    [
        "que",
        "como",
        "qual",
        "quais",
        "esta",
        "estao",
        "para",
        "com",
        "uma",
        "uns",
        "umas",
        "por",
        "dos",
        "das",
        "nos",
        "nas",
        "meu",
        "minha",
        "meus",
        "minhas",
        "isso",
        "esse",
        "essa",
        "tem",
        "tinha",
        "ainda",
        "onde",
        "quando",
        "projeto",
        "projetos",
        "falta",
    ]
)


def search_terms(text: str) -> set[str]:
    words = normalize_phrase(text.replace("-", " ").replace("_", " ")).split()
    return {word for word in words if len(word) >= MIN_TERM_LENGTH and word not in STOP_WORDS}


def rank_chunks(question: str, chunks: Sequence[str], limit: int) -> list[str]:
    """The chunks sharing the most terms with the question, best first; none shares -> []."""
    terms = search_terms(question)
    scored = [(len(terms & search_terms(chunk)), index) for index, chunk in enumerate(chunks)]
    best = sorted((item for item in scored if item[0] > 0), key=lambda item: (-item[0], item[1]))
    return [chunks[index] for _, index in best[:limit]]
