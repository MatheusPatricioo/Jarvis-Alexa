"""Builds the allowlist of actions, shared by every input channel (MQTT and voice)."""

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol, cast

from anthropic import Anthropic

from jarvis_agent.application.action_registry import ActionRegistry
from jarvis_agent.application.actions.create_project import CreateProjectAction
from jarvis_agent.application.actions.free_text import FreeTextAction
from jarvis_agent.application.actions.lock_computer import LockComputerAction
from jarvis_agent.application.actions.open_app import OpenAppAction
from jarvis_agent.application.actions.open_url import OpenUrlAction
from jarvis_agent.application.actions.run_routine import RunRoutineAction
from jarvis_agent.application.escalating_action_planner import EscalatingActionPlanner
from jarvis_agent.domain.action import Action
from jarvis_agent.infrastructure.claude_action_planner import ClaudeActionPlanner, ClaudeMessages
from jarvis_agent.infrastructure.claude_tools import ESCALATE_TOOL, build_action_tools
from jarvis_agent.infrastructure.directory_project_workspace import DirectoryProjectWorkspace
from jarvis_agent.infrastructure.json_app_catalog import JsonAppCatalog
from jarvis_agent.infrastructure.json_routine_catalog import JsonRoutineCatalog
from jarvis_agent.infrastructure.subprocess_app_launcher import SubprocessAppLauncher
from jarvis_agent.infrastructure.webbrowser_url_opener import WebbrowserUrlOpener
from jarvis_agent.infrastructure.windows_screen_locker import WindowsScreenLocker


class ActionSettings(Protocol):
    """What building the actions needs; AgentConfig and VoiceConfig both have it."""

    @property
    def apps_file(self) -> Path: ...
    @property
    def routines_file(self) -> Path: ...
    @property
    def projects_root(self) -> Path: ...
    @property
    def anthropic_api_key(self) -> str | None: ...
    @property
    def claude_fast_model(self) -> str: ...
    @property
    def claude_strong_model(self) -> str: ...


def configure_logging(log_directory: Path, file_name: str) -> None:
    log_directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_directory / file_name, encoding="utf-8"),
        ],
    )


def build_free_text_action(
    settings: ActionSettings, app_catalog: JsonAppCatalog, allowed_actions: list[Action]
) -> FreeTextAction:
    """Fast, cheap model first; the strong model only when the fast one escalates."""
    client = Anthropic(api_key=settings.anthropic_api_key)
    action_tools = build_action_tools(app_catalog.app_names())
    fast_planner = ClaudeActionPlanner(
        messages=cast(ClaudeMessages, client.messages),
        model=settings.claude_fast_model,
        tools=[*action_tools, ESCALATE_TOOL],
        effort="low",
    )
    strong_planner = ClaudeActionPlanner(
        messages=cast(ClaudeMessages, client.beta.messages),
        model=settings.claude_strong_model,
        tools=action_tools,
        effort="medium",
        # If the strong model declines, the API retries on a fallback model in the same call.
        extra_params={"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"},
    )
    return FreeTextAction(
        EscalatingActionPlanner(fast_planner, strong_planner), ActionRegistry(allowed_actions)
    )


def build_routine_actions(
    settings: ActionSettings, allowed_actions: list[Action]
) -> list[RunRoutineAction]:
    """Each routine in routines.json becomes one action whose steps use the allowlist."""
    step_actions = ActionRegistry(allowed_actions)
    routines = JsonRoutineCatalog.from_file(settings.routines_file).routines()
    return [RunRoutineAction(name, steps, step_actions) for name, steps in routines.items()]


def build_action_registry(
    settings: ActionSettings, channel_actions: Sequence[Action] = ()
) -> tuple[ActionRegistry, JsonAppCatalog, list[str]]:
    """The allowlist, the app catalog and the routine names (the voice matcher needs them).

    `channel_actions` are allowed on one channel only, like Pilot on the voice channel.
    """
    app_catalog = JsonAppCatalog.from_file(settings.apps_file)
    allowed_actions: list[Action] = [
        OpenAppAction(app_catalog, SubprocessAppLauncher()),
        OpenUrlAction(WebbrowserUrlOpener()),
        CreateProjectAction(DirectoryProjectWorkspace(settings.projects_root)),
        LockComputerAction(WindowsScreenLocker()),
    ]
    routine_actions = build_routine_actions(settings, allowed_actions)
    # Free-text phrases need Claude, so they are only accepted when a key is configured.
    free_text_actions: list[Action] = []
    if settings.anthropic_api_key:
        free_text_actions.append(build_free_text_action(settings, app_catalog, allowed_actions))
    registry = ActionRegistry(
        [*allowed_actions, *routine_actions, *free_text_actions, *channel_actions]
    )
    return registry, app_catalog, [routine.name for routine in routine_actions]
