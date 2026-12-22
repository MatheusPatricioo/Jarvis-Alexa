"""Which project folder a phrase is about: "capivara" for capivara-lora-training-pipeline."""

from collections.abc import Iterable

from minerva_agent.domain.phrase import normalize_phrase

MIN_PROJECT_WORD_LENGTH = 4


def spoken_project(name: str) -> str:
    return normalize_phrase(name.replace("-", " ").replace("_", " "))


def matching_projects(phrase: str, project_names: Iterable[str]) -> list[str]:
    """The projects a (normalized) phrase names: by full name, or else by a word of at least
    four letters of their name. More than one means the owner must choose."""
    padded = f" {phrase} "
    spoken = {name: spoken_project(name) for name in project_names}
    full = [name for name, words in spoken.items() if f" {words} " in padded]
    if full:
        return full
    hits = {
        name: sum(
            len(word) >= MIN_PROJECT_WORD_LENGTH and f" {word} " in padded
            for word in set(words.split())
        )
        for name, words in spoken.items()
    }
    best = max(hits.values(), default=0)
    return sorted(name for name, count in hits.items() if best and count == best)


# Words that only tie the phrase together: "no projeto minerva", "porque eu quero".
_LINKING_WORDS = frozenset(
    [
        "no",
        "na",
        "nos",
        "nas",
        "do",
        "da",
        "dos",
        "das",
        "de",
        "em",
        "o",
        "a",
        "os",
        "as",
        "um",
        "uma",
        "pro",
        "pra",
        "para",
        "projeto",
        "pasta",
        "porque",
        "pq",
        "que",
        "eu",
        "quero",
        "vou",
        "preciso",
        "e",
        "ai",
        "dai",
        "entao",
        "ali",
        "la",
        "aqui",
    ]
)


def has_task(rest: str, project: str | None) -> bool:
    """Whether "<app> <rest>" asks for more than opening the app (on the project):
    "no projeto minerva" does not; "porque eu quero testar uma coisa na capivara" does."""
    named = set(spoken_project(project).split()) if project else set()
    return any(
        word not in _LINKING_WORDS and word not in named and len(word) > 2
        for word in normalize_phrase(rest).split()
    )
