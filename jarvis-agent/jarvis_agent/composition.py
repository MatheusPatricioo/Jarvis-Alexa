"""Builds the allowlist of actions, shared by every input channel (MQTT and voice)."""

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from jarvis_agent.application.action_registry import ActionRegistry
from jarvis_agent.application.actions.create_project import CreateProjectAction
from jarvis_agent.application.actions.free_text import FreeTextAction
from jarvis_agent.application.actions.lock_computer import LockComputerAction
from jarvis_agent.application.actions.open_app import OpenAppAction
from jarvis_agent.application.actions.open_url import OpenUrlAction
from jarvis_agent.application.actions.run_routine import RunRoutineAction
from jarvis_agent.application.model_router import ModelRouter
from jarvis_agent.application.ports import TextModel
from jarvis_agent.areas import ActionArea
from jarvis_agent.domain.action import Action
from jarvis_agent.infrastructure.claude_code_model import ClaudeCodeModel
from jarvis_agent.infrastructure.config import AiSettings
from jarvis_agent.infrastructure.directory_project_workspace import DirectoryProjectWorkspace
from jarvis_agent.infrastructure.installed_apps import InstalledAppCatalog, build_app_catalog
from jarvis_agent.infrastructure.json_routine_catalog import JsonRoutineCatalog
from jarvis_agent.infrastructure.model_action_planner import (
    ModelActionPlanner,
    default_planner_actions,
)
from jarvis_agent.infrastructure.ollama_model import OllamaModel
from jarvis_agent.infrastructure.ollama_server import OllamaServer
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
    def ai(self) -> AiSettings: ...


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


def start_local_model(ai: AiSettings) -> None:
    """Starts the portable Ollama if it is configured and not running yet."""
    if ai.ollama_executable and ai.ollama_data_directory:
        OllamaServer(ai.ollama_executable, ai.ollama_data_directory, ai.ollama_url).ensure_running()


def build_model_router(ai: AiSettings) -> ModelRouter:
    """Local model on the GPU and Claude Code, in the orders set in .env."""
    models: dict[str, TextModel] = {
        "local": OllamaModel(ai.ollama_url, ai.local_model),
        "claude_code": ClaudeCodeModel(ai.claude_code_executable, ai.claude_code_model),
    }
    return ModelRouter(models, ai.simple_order, ai.complex_order, ai.complexity)


def build_routine_actions(
    settings: ActionSettings, allowed_actions: list[Action]
) -> list[RunRoutineAction]:
    """Each routine in routines.json becomes one action whose steps use the allowlist."""
    step_actions = ActionRegistry(allowed_actions)
    routines = JsonRoutineCatalog.from_file(settings.routines_file).routines()
    return [RunRoutineAction(name, steps, step_actions) for name, steps in routines.items()]


def build_action_registry(
    settings: ActionSettings,
    channel_actions: Sequence[Action] = (),
    areas: Sequence[ActionArea] = (),
) -> tuple[ActionRegistry, InstalledAppCatalog, list[str]]:
    """The allowlist, the app catalog and the routine names (the voice matcher needs them).

    `channel_actions` are allowed on one channel only, like Pilot on the voice channel.
    `areas` add their actions to the allowlist and to what the AI planner may choose.
    """
    app_catalog = build_app_catalog(settings.apps_file)
    allowed_actions: list[Action] = [
        OpenAppAction(app_catalog, SubprocessAppLauncher()),
        OpenUrlAction(WebbrowserUrlOpener()),
        CreateProjectAction(DirectoryProjectWorkspace(settings.projects_root)),
        LockComputerAction(WindowsScreenLocker()),
        *(action for area in areas for action in area.actions),
    ]
    routine_actions = build_routine_actions(settings, allowed_actions)
    planner_actions = [
        *default_planner_actions(app_catalog.app_names()),
        *(action for area in areas for action in area.planner_actions),
    ]
    planner = ModelActionPlanner(build_model_router(settings.ai), planner_actions)
    free_text = FreeTextAction(planner, ActionRegistry(allowed_actions))
    registry = ActionRegistry([*allowed_actions, *routine_actions, free_text, *channel_actions])
    return registry, app_catalog, [routine.name for routine in routine_actions]
