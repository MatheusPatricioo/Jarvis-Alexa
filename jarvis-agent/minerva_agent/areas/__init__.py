"""Areas of Minerva (folders and apps, web and weather, system, ...), each in its own module.

An area brings its actions (added to the allowlist), the phrases the voice matcher knows
without any model, and the actions the AI planner may choose. It reads its own .env
variables, so adding an area touches only its module and the list in `build_areas`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.domain.action import Action
from minerva_agent.infrastructure.model_action_planner import PlannerAction
from minerva_agent.infrastructure.portuguese_command_matcher import PhraseRule


@dataclass(frozen=True)
class ActionArea:
    actions: Sequence[Action] = field(default_factory=tuple)
    phrase_rules: Sequence[PhraseRule] = field(default_factory=tuple)
    planner_actions: Sequence[PlannerAction] = field(default_factory=tuple)


class _NobodyToAsk:
    """Without the voice channel nobody can say "sim", so a step that must ask does not run."""

    def confirm(self, question: str) -> bool:
        return False


NO_VOICE_GATE = ConfirmationGate(_NobodyToAsk())


def build_areas(
    environment: Mapping[str, str], gate: ConfirmationGate = NO_VOICE_GATE
) -> list[ActionArea]:
    """Every area, in the order their phrase rules are tried.

    `gate` is what a risky step (admin rights, deleting) asks before it runs.
    """
    # Imported here: each area module imports ActionArea from this package.
    from minerva_agent.areas.complex import build_complex_area
    from minerva_agent.areas.folders_apps import build_folders_apps_area
    from minerva_agent.areas.spotify import build_spotify_area
    from minerva_agent.areas.system import build_system_area
    from minerva_agent.areas.web_weather import web_weather_area

    return [
        # Before folders and apps: "abre o Spotify e coloca X" is one request, not an app.
        build_spotify_area(environment),
        build_folders_apps_area(environment, gate),
        build_system_area(environment, gate),
        web_weather_area(environment),
        build_complex_area(),
    ]
