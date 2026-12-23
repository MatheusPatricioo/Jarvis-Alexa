"""Builds the allowlist of actions, shared by every input channel (MQTT and voice)."""

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.actions.create_project import CreateProjectAction
from minerva_agent.application.actions.free_text import FreeTextAction
from minerva_agent.application.actions.lock_computer import LockComputerAction
from minerva_agent.application.actions.open_app import OpenAppAction
from minerva_agent.application.actions.open_url import OpenUrlAction
from minerva_agent.application.actions.run_routine import RunRoutineAction
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.application.conversation import Conversation
from minerva_agent.application.model_router import ModelRouter
from minerva_agent.application.ports import TextModel
from minerva_agent.areas import ActionArea
from minerva_agent.areas.spotify import APP_SCHEMES, AppFirstUrlOpener, spotify_installed
from minerva_agent.domain.action import Action
from minerva_agent.infrastructure.claude_code_model import ClaudeCodeModel
from minerva_agent.infrastructure.cloud_model import CloudKeys, CloudModel
from minerva_agent.infrastructure.config import AiSettings
from minerva_agent.infrastructure.directory_project_workspace import DirectoryProjectWorkspace
from minerva_agent.infrastructure.duckduckgo_search import DuckDuckGoSearch
from minerva_agent.infrastructure.guardrails_setup import guard
from minerva_agent.infrastructure.installed_apps import InstalledAppCatalog, build_app_catalog
from minerva_agent.infrastructure.json_routine_catalog import JsonRoutineCatalog
from minerva_agent.infrastructure.model_action_planner import (
    ModelActionPlanner,
    default_planner_actions,
)
from minerva_agent.infrastructure.ollama_model import OllamaModel
from minerva_agent.infrastructure.ollama_server import OllamaServer
from minerva_agent.infrastructure.subprocess_app_launcher import SubprocessAppLauncher
from minerva_agent.infrastructure.webbrowser_url_opener import AppUriOpener, WebbrowserUrlOpener
from minerva_agent.infrastructure.windows_focus import FocusFirstAppLauncher
from minerva_agent.infrastructure.windows_screen_locker import WindowsScreenLocker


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


# Measured warm 0.7 s, cold 3.9 s on the 4060; past 12 s the GPU is busy (CS2 took it past
# 20 s), so Claude answers instead.
LOCAL_TIMEOUT_S = 12.0
# What every action did, secrets hidden; next to the main log.
ACTION_LOG_FILE = "actions.log"
# Enough for a web search and a short answer; past it the voice gets "a IA não respondeu".
CLAUDE_TIMEOUT_S = 90.0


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
    actions = logging.FileHandler(log_directory / ACTION_LOG_FILE, encoding="utf-8")
    actions.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logging.getLogger("minerva_agent.actions").addHandler(actions)


def start_local_model(ai: AiSettings) -> None:
    """Starts the portable Ollama if it is configured and not running yet."""
    if ai.ollama_executable and ai.ollama_data_directory:
        OllamaServer(ai.ollama_executable, ai.ollama_data_directory, ai.ollama_url).ensure_running()


def guarded_local(ai: AiSettings, model: str) -> TextModel:
    """A local model always answers behind the guardrails of guardrails.toml."""
    local = OllamaModel(ai.ollama_url, model, timeout_s=LOCAL_TIMEOUT_S)
    return guard(local, ai.guardrails_file, ai.ollama_url, ai.guardrails_log)[0]


def build_model_router(ai: AiSettings) -> ModelRouter:
    """Free cloud, local models on the GPU and Claude Code, in the orders set in .env.
    A model that is not set up (no cloud key file, no fast model) is left out."""
    models: dict[str, TextModel] = {
        # A local model slower than this (a busy GPU: 77 s in a demo with CS2 open) hands the
        # request to Claude instead of leaving the owner waiting.
        "local": guarded_local(ai, ai.local_model),
        "claude_code": ClaudeCodeModel(
            ai.claude_code_executable, ai.claude_code_model, timeout_s=CLAUDE_TIMEOUT_S, web=True
        ),
    }
    if ai.cloud_keys_file is not None:
        keys = CloudKeys(ai.cloud_keys_file)
        models["cloud"] = CloudModel(ai.cloud_provider, keys, ai.cloud_model)
    if ai.local_fast_model:
        models["local_fast"] = guarded_local(ai, ai.local_fast_model)

    def known(order: tuple[str, ...]) -> list[str]:
        return [name for name in order if name in models]

    return ModelRouter(models, known(ai.simple_order), known(ai.complex_order), ai.complexity)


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
    conversation: Conversation | None = None,
    gate: ConfirmationGate | None = None,
) -> tuple[ActionRegistry, InstalledAppCatalog, list[str], str]:
    """The allowlist, the app catalog, the routine names (the voice matcher needs them) and
    the planner's system prompt (warming the local model with it caches it).

    `channel_actions` are allowed on one channel only, like Pilot on the voice channel.
    `areas` add their actions to the allowlist and to what the AI planner may choose.
    """
    app_catalog = build_app_catalog(settings.apps_file)
    allowed_actions: list[Action] = [
        OpenAppAction(app_catalog, FocusFirstAppLauncher(SubprocessAppLauncher())),
        OpenUrlAction(
            AppFirstUrlOpener(
                spotify_installed(app_catalog.app_names),
                AppUriOpener(APP_SCHEMES),
                WebbrowserUrlOpener(),
            )
        ),
        CreateProjectAction(DirectoryProjectWorkspace(settings.projects_root)),
        LockComputerAction(WindowsScreenLocker()),
        *(action for area in areas for action in area.actions),
    ]
    routine_actions = build_routine_actions(settings, allowed_actions)
    planner_actions = [
        *default_planner_actions(app_catalog.app_names),
        *(action for area in areas for action in area.planner_actions),
    ]
    # `conversation` gives the planner the last exchanges, for follow-ups.
    planner = ModelActionPlanner(
        build_model_router(settings.ai), planner_actions, conversation, DuckDuckGoSearch().snippets
    )
    free_text = FreeTextAction(planner, ActionRegistry(allowed_actions), gate)
    registry = ActionRegistry([*allowed_actions, *routine_actions, free_text, *channel_actions])
    routine_names = [routine.name for routine in routine_actions]
    return registry, app_catalog, routine_names, planner.system_prompt
