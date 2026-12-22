"""What a transcript says about who spoke: the owner talking over Minerva, or Whisper
inventing words from noise.

`_words` and `is_barge_in` are copied from Open Ultron's ultron_desktop.py
(Copyright 2026 Nitish, Apache-2.0; see third_party/open-ultron). Changed: accented
Portuguese letters count as word letters, and the hallucination list is Portuguese.
"""

import re

from minerva_agent.domain.phrase import normalize_phrase

# Whisper's usual inventions on silence or noise in Portuguese (YouTube subtitle credits).
_HALLUCINATION = re.compile(
    r"^\W*(?:obrigad[oa](?: por assistir)?|legendas? (?:pela|por) .*|inscreva se.*"
    r"|ate a proxima|amara org.*)\W*$"
)


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9']+", normalize_phrase(text)) if len(w) > 2]


def is_barge_in(heard: str, said: list[str]) -> bool:
    """The user talking over Minerva: 3+ real words, under 30% of them his own. Whisper
    invents words from short noise ("I'm sorry, I'm sorry"), so two isn't enough."""
    words, spoken = _words(heard), set(_words(" ".join(said)))
    return len(words) >= 3 and sum(w in spoken for w in words) < 0.3 * len(words)


def is_hallucination(heard: str) -> bool:
    """A transcript Whisper makes up from noise, never a request."""
    return bool(_HALLUCINATION.match(normalize_phrase(heard)))
