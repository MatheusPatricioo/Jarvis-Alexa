"""Avatar area: show, hide, restyle and ascend the avatar by voice.

Built by the voice channel (it needs the running avatar server), not by `build_areas`.
"""

import re

from minerva_agent.application.actions.avatar import (
    FORM_PREFIX,
    PRESET_PREFIX,
    AvatarAction,
    AvatarControl,
    valid_target,
)
from minerva_agent.areas import ActionArea
from minerva_agent.domain.command import Command
from minerva_agent.infrastructure.model_action_planner import PlannerAction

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
FORMS = (
    (
        re.compile(r"^(?:ascende|ascenda|ascender|(?:modo )?ascensao|forma divina|modo divino)$"),
        3,
    ),
    (re.compile(r"^(?:ascensao|forma|presenca) completa$"), 4),
    (re.compile(r"^(?:(?:volta|volte|voltar) (?:pro|para o|ao) orbe?|forma compacta)$"), 1),
    (re.compile(r"^forma (?:automatica|do preset)$"), 0),
)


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
    for pattern, level in FORMS:
        if pattern.match(phrase):
            return Command("avatar", target=f"{FORM_PREFIX}{level}")
    return None


PLANNER_ACTION = PlannerAction(
    "avatar",
    "show or hide Minerva's on-screen avatar, open the Avatar Studio, switch its look or "
    'its form. target is "show", "hide", "studio", "preset:<name>" (e.g. preset:Ultron) '
    'or "form:<0-4>" (1 compact orb, 2 expanded orb, 3 ascended figure, 4 full presence, '
    "0 back to the preset's form)",
    valid_target,
)


def avatar_area(control: AvatarControl) -> ActionArea:
    return ActionArea(
        actions=[AvatarAction(control)],
        phrase_rules=[avatar_rule],
        planner_actions=[PLANNER_ACTION],
    )
