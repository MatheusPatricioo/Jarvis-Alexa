"""Areas of Jarvis (folders and apps, web and weather, system, ...), each in its own module.

An area brings its actions (added to the allowlist), the phrases the voice matcher knows
without any model, and the actions the AI planner may choose. It reads its own .env
variables, so adding an area touches only its module and the list in `build_areas`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from jarvis_agent.domain.action import Action
from jarvis_agent.infrastructure.model_action_planner import PlannerAction
from jarvis_agent.infrastructure.portuguese_command_matcher import PhraseRule


@dataclass(frozen=True)
class ActionArea:
    actions: Sequence[Action] = field(default_factory=tuple)
    phrase_rules: Sequence[PhraseRule] = field(default_factory=tuple)
    planner_actions: Sequence[PlannerAction] = field(default_factory=tuple)


def build_areas(environment: Mapping[str, str]) -> list[ActionArea]:
    """Every area, in the order their phrase rules are tried."""
    # Imported here: each area module imports ActionArea from this package.
    from jarvis_agent.application.confirmation_gate import ConfirmationGate, load_policies
    from jarvis_agent.areas.folders_apps import build_folders_apps_area
    from jarvis_agent.infrastructure.message_box_confirmer import MessageBoxConfirmer

    # shortcut: a Yes/No box asks for confirmation until the voice confirmer is plugged in.
    gate = ConfirmationGate(MessageBoxConfirmer("Jarvis"), load_policies(environment))
    return [
        build_folders_apps_area(environment, gate),
    ]
