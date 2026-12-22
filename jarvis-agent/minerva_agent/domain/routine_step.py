from dataclasses import dataclass


@dataclass(frozen=True)
class RoutineStep:
    """One allowlisted action that a routine runs, like opening VS Code."""

    action: str
    target: str | None = None
