from typing import Protocol

from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command


class VolumeControl(Protocol):
    """The PC's main speaker volume. Every method raises OSError when Windows refuses."""

    def up(self) -> None: ...

    def down(self) -> None: ...

    def mute(self) -> None: ...

    def unmute(self) -> None: ...

    def set_level(self, percent: int) -> None: ...


REPLIES = {
    "up": "Aumentei o volume.",
    "down": "Abaixei o volume.",
    "mute": "Som mutado.",
    "unmute": "Som de volta.",
}


class SetVolumeAction:
    """target: up, down, mute, unmute, or a level from 0 to 100."""

    name = "set_volume"

    def __init__(self, volume: VolumeControl) -> None:
        self._volume = volume

    def execute(self, command: Command) -> ActionResult:
        target = (command.target or "").strip()
        try:
            if target in REPLIES:
                getattr(self._volume, target)()
                return ActionResult.reply(REPLIES[target])
            if target.isdigit() and 0 <= int(target) <= 100:
                self._volume.set_level(int(target))
                return ActionResult.reply(f"Volume em {int(target)} por cento.")
        except OSError as error:
            return ActionResult.failed(f"o Windows não deixou mudar o volume ({error})")
        return ActionResult.failed(f"não entendi o volume '{target}': diga de 0 a 100")
