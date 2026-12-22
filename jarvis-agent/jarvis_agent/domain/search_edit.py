"""Simple spoken edits of a search, without any AI: swap a number, a word, add or drop one.

Phrases come normalized (normalize_phrase). Each edit only applies when it makes sense on
the current search (the word to swap or drop is in it), so "tira o avatar" or "troca o
avatar pro Ultron" never touch a search about CS2. Anything else returns None and goes on
to the other rules or the AI.
"""

import re

_SWAP_VERBS = r"(?:troca|troque|trocar|muda|mude|mudar|substitui|substitua|altera|altere)"
_SWAP = re.compile(
    rf"\b{_SWAP_VERBS} (?:o |a |os |as )?(?:termo |palavra )?(?P<old>.+?) "
    r"(?:por|pra|para|pelo|pela) (?:o |a |os |as )?(?P<new>.+)$"
)
_ADD = re.compile(
    r"\b(?:(?:adiciona|adicione|acrescenta|acrescente|inclui|inclua)(?: tambem)?"
    r"|(?:coloca|coloque|bota|bote|poe|ponha) tambem) (?:o termo |a palavra )?(?P<term>.+)$"
)
_DROP = re.compile(
    r"\b(?:(?:tira|tire|remove|remova|apaga|apague) (?:o termo |a palavra |o |a |os |as )?"
    r"|sem (?:o |a |os |as )?)(?P<term>.+)$"
)
# "muda pra 2025", "agora em 2024", "troca o ano para 2025"
_NUMBER_CUE = re.compile(rf"\b(?:{_SWAP_VERBS}|edita|edite|coloca|bota|poe|agora|para|pra|em)\b")
_TAIL = re.compile(
    r" (?:d|n)?(?:a|essa|esta) (?:pesquisa|busca)$|^(?:d|n)?(?:a|essa) (?:pesquisa|busca) "
)
# A percentage ("volume em 75%") is never a search's number.
_NUMBER = re.compile(r"\b\d+\b(?!%)")
# The only words an edit may carry besides the edit itself, so "troca o avatar pro 2" or
# "abre o chrome sem som" are never read as edits of the search.
_FILLER = frozenset({"agora", "e", "entao", "nao", "ok", "edita", "edite", "editar", "essa", "esta",
                     "mesma", "pesquisa", "busca", "video", "videos", "para", "pra", "na", "nessa",
                     "da", "dessa", "o", "a", "os", "as", "em", "de", "do", "no", "ano", "por", "pelo",
                     "pela", "troca", "troque", "trocar", "muda", "mude", "mudar", "altera", "altere",
                     "alterar", "substitui", "substitua", "coloca", "bota", "poe"})  # fmt: skip
_ARTICLES = frozenset({"o", "a", "os", "as", "um", "uma", "uns", "umas"})
_MAX_ADDED_WORDS = 3


def edit_query(query: str, phrase: str) -> str | None:
    """The search after the spoken edit, or None when the phrase is not a simple edit."""
    phrase = _TAIL.sub(" ", phrase).strip()
    words = query.split()
    if (found := _SWAP.search(phrase)) and _only_filler(phrase[: found.start()]):
        old, new = _clean(found["old"]), _clean(found["new"])
        if old and new and _has(words, old):
            return _replace(query, old, new)
    if (found := _DROP.search(phrase)) and _only_filler(phrase[: found.start()]):
        term = _clean(found["term"])
        if _has(words, term) and term != query:
            return " ".join(_replace(query, term, "").split())
    if (found := _ADD.search(phrase)) and _only_filler(phrase[: found.start()]):
        term = _clean(found["term"])
        # "adiciona um lembrete pra amanhã" is another order, not a search term.
        added = term.split()
        if added and len(added) <= _MAX_ADDED_WORDS and added[0] not in _ARTICLES:
            return None if _has(words, term) else f"{query} {term}"
    return _swap_number(query, phrase)


def _only_filler(text: str) -> bool:
    return set(text.split()) <= _FILLER


def _swap_number(query: str, phrase: str) -> str | None:
    spoken = _NUMBER.findall(phrase)
    if len(spoken) != 1 or not _NUMBER_CUE.search(phrase):
        return None
    if not _only_filler(_NUMBER.sub(" ", phrase)):
        return None
    new = spoken[0]
    present = _NUMBER.findall(query)
    # With several numbers, only one of the same length (a year for a year) is clear.
    candidates = present if len(present) == 1 else [n for n in present if len(n) == len(new)]
    if len(candidates) != 1 or candidates[0] == new:
        return None
    return re.sub(rf"\b{candidates[0]}\b", new, query, count=1)


def _clean(text: str) -> str:
    return _TAIL.sub(" ", f" {text} ").strip()


def _has(words: list[str], term: str) -> bool:
    size = len(term.split())
    return bool(size) and any(
        words[i : i + size] == term.split() for i in range(len(words) - size + 1)
    )


def _replace(query: str, old: str, new: str) -> str:
    return re.sub(rf"\b{re.escape(old)}\b", new, query, count=1).strip()
