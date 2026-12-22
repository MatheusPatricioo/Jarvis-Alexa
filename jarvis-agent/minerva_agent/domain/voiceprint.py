"""The owner's voiceprint: one averaged speaker embedding, compared by cosine similarity."""

import math
from collections.abc import Sequence
from dataclasses import dataclass


def _unit(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        raise ValueError("an all-zero embedding has no direction (silent audio?)")
    return [value / norm for value in vector]


def cosine_similarity(first: Sequence[float], second: Sequence[float]) -> float:
    """1.0 is the same direction (same voice), 0 unrelated."""
    if len(first) != len(second):
        raise ValueError(f"embeddings differ in size: {len(first)} and {len(second)}")
    return sum(a * b for a, b in zip(_unit(first), _unit(second), strict=True))


@dataclass(frozen=True)
class Voiceprint:
    embedding: tuple[float, ...]
    model: str
    """The embedding model it came from: prints from different models do not compare."""

    @classmethod
    def average(cls, embeddings: Sequence[Sequence[float]], model: str) -> "Voiceprint":
        if not embeddings:
            raise ValueError("a voiceprint needs at least one sample")
        units = [_unit(embedding) for embedding in embeddings]
        mean = [sum(column) / len(units) for column in zip(*units, strict=True)]
        return cls(tuple(_unit(mean)), model)

    def similarity(self, embedding: Sequence[float]) -> float:
        return cosine_similarity(self.embedding, embedding)
