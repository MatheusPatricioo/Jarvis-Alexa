"""What Minerva says out loud: the audio of one reply and how text is made fit to speak."""

import re
from dataclasses import dataclass

# Markdown and code marks the screen shows but a voice should not read.
_MARKS = re.compile(r"[*_`#>|~]+|\[(?P<link>[^\]]*)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+")
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s")


@dataclass(frozen=True)
class SpokenAudio:
    """Mono 16-bit little-endian PCM at `sample_rate`."""

    pcm: bytes
    sample_rate: int

    @property
    def duration_s(self) -> float:
        return len(self.pcm) / 2 / self.sample_rate if self.sample_rate else 0.0


def speakable(text: str, max_chars: int) -> str:
    """The text as it should be said: no markdown, links or code marks, and cut at the last
    whole sentence within `max_chars` (the screen still shows everything)."""
    text = _URL.sub("o link", _MARKS.sub(lambda m: m["link"] or "", text))
    text = " ".join(text.split())
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    ends = [match.start() for match in _SENTENCE_END.finditer(cut + " ")]
    return cut[: ends[-1]].strip() if ends else cut.rsplit(" ", 1)[0] + "…"
