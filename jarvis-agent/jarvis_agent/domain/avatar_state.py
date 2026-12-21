from enum import StrEnum


class AvatarState(StrEnum):
    """What Jarvis is doing, as the on-screen avatar shows it."""

    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
