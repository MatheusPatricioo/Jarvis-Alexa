from enum import StrEnum


class AvatarState(StrEnum):
    """What Minerva is doing, as the on-screen avatar shows it."""

    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    EXECUTING = "executing"
    ERROR = "error"
    LOCKED = "locked"
    """Windows is locked: the avatar rests until the owner unlocks it."""
