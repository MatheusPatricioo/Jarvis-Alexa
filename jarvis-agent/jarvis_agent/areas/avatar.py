"""Avatar area: show, hide and restyle the avatar by voice.

Built by the voice channel (it needs the running avatar server), not by `build_areas`.
"""

import re

from jarvis_agent.application.actions.avatar import (
    PRESET_PREFIX,
    AvatarAction,
    AvatarControl,
    valid_target,
)
from jarvis_agent.areas import ActionArea
from jarvis_agent.domain.command import Command
from jarvis_agent.infrastructure.model_action_planner import PlannerAction

# Phrases come in normalized: lower case, no accents, no punctuation.
AVATAR = r"(?:o |a )?(?:avatar|bolinha|orbe?)"
SHOW = re.compile(rf"^(?:mostra|mostre|mostrar|abre|abra|abrir|liga|ligar|volta) {AVATAR}$")
HIDE = re.compile(
    rf"^(?:esconde|esconda|esconder|fecha|feche|fechar|desliga|desligar|tira|some com) {AVATAR}$"
)
STUDIO = re.compile(
    r"^(?:abre|abra|abrir|mostra) (?:o )?(?:estudio do avatar|avatar studio|estudio de avatar)$"
)
PRESET = re.compile(
    rf"^(?:muda|mude|mudar|troca|troque|trocar|coloca|coloque|usa|use|usar) {AVATAR} "
    r"(?:para|pra|pro|por|no|na|de) (?:o |a )?(?P<name>.+)$"
)
MODE = re.compile(
    r"^(?:(?:ativa|ativar|liga|ligar) (?:o )?|entra no |entrar no )?modo (?P<mode>cinema|foco|focus)$"
)
MODE_PRESETS = {"cinema": "cinema mode", "foco": "focus mode", "focus": "focus mode"}


def avatar_rule(phrase: str) -> Command | None:
    if SHOW.match(phrase):
        return Command("avatar", target="show")
    if HIDE.match(phrase):
        return Command("avatar", target="hide")
    if STUDIO.match(phrase):
        return Command("avatar", target="studio")
    if preset := PRESET.match(phrase):
        return Command("avatar", target=PRESET_PREFIX + preset["name"])
    if mode := MODE.match(phrase):
        return Command("avatar", target=PRESET_PREFIX + MODE_PRESETS[mode["mode"]])
    return None


PLANNER_ACTION = PlannerAction(
    "avatar",
    "show or hide Jarvis's on-screen avatar, open the Avatar Studio, or switch its look. "
    'target is "show", "hide", "studio" or "preset:<name>" (e.g. preset:Ultron)',
    valid_target,
)


def avatar_area(control: AvatarControl) -> ActionArea:
    return ActionArea(
        actions=[AvatarAction(control)],
        phrase_rules=[avatar_rule],
        planner_actions=[PLANNER_ACTION],
    )
