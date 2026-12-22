from typing import Protocol

from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command

COMMANDS = ("show", "hide", "studio")
PRESET_PREFIX = "preset:"
FORM_PREFIX = "form:"
FORM_REPLIES = {
    0: "A forma volta a seguir o avatar escolhido.",
    1: "Voltei para o orbe.",
    2: "Orbe expandido.",
    3: "Forma ascendida.",
    4: "Presença completa.",
}
"""form:0 hands the form back to the preset; 1 to 4 are the Stage 10 forms."""
FORM_TARGETS = {f"{FORM_PREFIX}{level}": level for level in FORM_REPLIES}


class AvatarControl(Protocol):
    def show(self) -> None: ...

    def hide(self) -> None: ...

    def open_studio(self) -> None: ...

    def use_preset(self, spoken_name: str) -> str | None:
        """Puts the preset with that name on screen; returns its real name, or None."""
        ...

    def set_form(self, level: int) -> None: ...


def valid_target(target: str) -> bool:
    return (
        target in COMMANDS
        or target in FORM_TARGETS
        or (target.startswith(PRESET_PREFIX) and len(target) > len(PRESET_PREFIX))
    )


class AvatarAction:
    """'mostra o avatar', 'esconde o avatar', 'abre o estúdio do avatar', 'muda o
    avatar para Ultron' and 'ascende' / 'volta pro orbe'. Only changes how Minerva looks,
    never what it may do."""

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
        if target in FORM_TARGETS:
            level = FORM_TARGETS[target]
            self._control.set_form(level)
            return ActionResult.reply(FORM_REPLIES[level])
        return ActionResult.failed(f"comando de avatar desconhecido: '{target}'")
