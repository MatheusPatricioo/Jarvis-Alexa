from dataclasses import dataclass


@dataclass(frozen=True)
class Reminder:
    id: int
    due: float
    """Unix time it fires at."""
    what: str
    """What to remind, as said; empty for a plain timer."""
