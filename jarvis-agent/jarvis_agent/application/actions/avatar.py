from typing import Protocol

from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command

COMMANDS = ("show", "hide", "studio")
PRESET_PREFIX = "preset:"


class AvatarControl(Protocol):
    def show(self) -> None: ...

    def hide(self) -> None: ...

    def open_studio(self) -> None: ...

    def use_preset(self, spoken_name: str) -> str | None:
        """Puts the preset with that name on screen; returns its real name, or None."""
        ...


def valid_target(target: str) -> bool:
    return target in COMMANDS or (target.startswith(PRESET_PREFIX) and len(target) > 7)


class AvatarAction:
    """'mostra o avatar', 'esconde o avatar', 'abre o estúdio do avatar' and 'muda o
    avatar para Ultron'. Only changes how Jarvis looks, never what it may do."""

    name = "avatar"

    def __init__(self, control: AvatarControl) -> None:
        self._control = control

    def execute(self, command: Command) -> ActionResult:
        target = command.target or ""
        if target == "show":
            self._control.show()
            return ActionResult.done("avatar na tela")
        if target == "hide":
            self._control.hide()
            return ActionResult.done("avatar escondido")
        if target == "studio":
            self._control.open_studio()
            return ActionResult.reply("Abri o Avatar Studio.")
        if target.startswith(PRESET_PREFIX):
            spoken = target.removeprefix(PRESET_PREFIX).strip()
            name = self._control.use_preset(spoken)
            if name is None:
                return ActionResult.failed(f"não achei um avatar chamado '{spoken}'")
            return ActionResult.reply(f"Avatar trocado para {name}.")
        return ActionResult.failed(f"comando de avatar desconhecido: '{target}'")
