"""How the owner says an installed app's name: "cs" for Counter-Strike 2, "phpstorm" for
PhpStorm 2026.2.3, "faceit" for FACEIT. Spoken keys are normalized and without spaces."""

import difflib
import re
from collections.abc import Callable, Iterable

from minerva_agent.domain.phrase import normalize_phrase

_VERSION = re.compile(r"^v?\d+(?:[.\d]*)$")
MIN_FIRST_WORD = 4
# Whisper cuts or bends names ("spotif", "discordi"): a close spelling of a long name counts.
MIN_FUZZY_LENGTH = 5
FUZZY_CUTOFF = 0.85


def spoken_key(name: str) -> str:
    return normalize_phrase(name.replace("_", " ").replace("-", " ")).replace(" ", "")


def _aliases(name: str) -> set[str]:
    words = normalize_phrase(name.replace("_", " ").replace("-", " ")).split()
    if not words:
        return set()
    plain = list(words)
    while len(plain) > 1 and _VERSION.match(plain[-1]):
        plain.pop()  # "phpstorm 2026.2.3" -> "phpstorm", "counter strike 2" -> "counter strike"
    aliases = {"".join(plain)}
    if len(words) > 1:
        aliases.add(
            "".join(w[0] for w in words if not _VERSION.match(w))
            + "".join(w for w in words if _VERSION.match(w))
        )  # "counter strike 2" -> "cs2"
        if len(plain) > 1:
            aliases.add("".join(w[0] for w in plain))  # -> "cs"
    if len(plain[0]) >= MIN_FIRST_WORD:
        # "gamers club anti cheat" -> "gamers", "gamersclub", "gamersclubanti"
        aliases.update("".join(plain[:size]) for size in range(1, len(plain)))
    return aliases


def spoken_index(names: Iterable[str]) -> dict[str, str]:
    """Spoken key -> app name. Full names always count; a shorter alias only when a single
    app has it, so "steam" never stands for both Steam and Steam VR."""
    names = list(names)
    index = {spoken_key(name): name for name in names}
    owners: dict[str, set[str]] = {}
    for name in names:
        for alias in _aliases(name):
            owners.setdefault(alias, set()).add(name)
    for alias, apps in owners.items():
        if len(apps) == 1 and alias not in index:
            index[alias] = next(iter(apps))
    return index


class LiveSpokenIndex:
    """spoken_index over a list that changes (apps installed while Minerva runs): rebuilt
    only when the names change. `extra` adds fixed aliases ("editor" -> PhpStorm)."""

    def __init__(
        self,
        names: Iterable[str] | Callable[[], Iterable[str]],
        extra: dict[str, str] | None = None,
    ) -> None:
        fixed = () if callable(names) else tuple(names)
        self._names: Callable[[], Iterable[str]] = names if callable(names) else lambda: fixed
        self._extra = dict(extra or {})
        self._seen: tuple[str, ...] | None = None
        self._index: dict[str, str] = {}

    def get(self) -> dict[str, str]:
        names = tuple(self._names())
        if names != self._seen:
            index = spoken_index(names)
            index.update({spoken_key(k): v for k, v in self._extra.items() if v in names})
            self._index, self._seen = index, names
        return self._index

    def find(self, spoken: str) -> str | None:
        """The app a spoken name stands for: its key, or a single word one letter or so off
        (several words would swallow the rest of the phrase: "chrome no" is not Chrome)."""
        index = self.get()
        key = spoken_key(spoken)
        if key in index or len(key) < MIN_FUZZY_LENGTH or len(spoken.split()) > 1:
            return index.get(key)
        close = difflib.get_close_matches(key, index, n=2, cutoff=FUZZY_CUTOFF)
        # Two near names ("steam", "steamvr") is a guess, not a match.
        return index[close[0]] if len(close) == 1 else None
