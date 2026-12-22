from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True)
class ScreenControl:
    """One thing Pilot can act on in the active window, numbered for the model."""

    number: int
    name: str
    kind: str
    is_password: bool = False


@dataclass(frozen=True)
class Screen:
    window_title: str
    controls: tuple[ScreenControl, ...]

    def control(self, number: int | None) -> ScreenControl | None:
        return next((c for c in self.controls if c.number == number), None)


class PilotStepKind(StrEnum):
    CLICK = "click"
    TYPE = "type"
    PRESS = "press"
    SCROLL = "scroll"
    WAIT = "wait"
    SAY = "say"
    DONE = "done"


@dataclass(frozen=True)
class PilotStep:
    """One action on the PC. CLICK and TYPE name a control; the rest carry their text."""

    kind: PilotStepKind
    control: int | None = None
    text: str = ""
