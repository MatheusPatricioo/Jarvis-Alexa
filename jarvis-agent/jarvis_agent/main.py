import logging
import os
from typing import cast

from anthropic import Anthropic
from dotenv import load_dotenv

from jarvis_agent.application.action_registry import ActionRegistry
from jarvis_agent.application.actions.create_project import CreateProjectAction
from jarvis_agent.application.actions.free_text import FreeTextAction
from jarvis_agent.application.actions.open_app import OpenAppAction
from jarvis_agent.application.actions.open_url import OpenUrlAction
from jarvis_agent.application.escalating_action_planner import EscalatingActionPlanner
from jarvis_agent.application.process_command import ProcessCommandUseCase
from jarvis_agent.domain.action import Action
from jarvis_agent.infrastructure.claude_action_planner import ClaudeActionPlanner, ClaudeMessages
from jarvis_agent.infrastructure.claude_tools import ESCALATE_TOOL, build_action_tools
from jarvis_agent.infrastructure.config import AgentConfig, load_config
from jarvis_agent.infrastructure.directory_project_workspace import DirectoryProjectWorkspace
from jarvis_agent.infrastructure.json_app_catalog import JsonAppCatalog
from jarvis_agent.infrastructure.json_command_parser import JsonCommandParser
from jarvis_agent.infrastructure.logging_outcome_listener import LoggingOutcomeListener
from jarvis_agent.infrastructure.mqtt_event_publisher import MqttEventPublisher
from jarvis_agent.infrastructure.mqtt_listener import MqttListener, create_mqtt_client
from jarvis_agent.infrastructure.subprocess_app_launcher import SubprocessAppLauncher
from jarvis_agent.infrastructure.webbrowser_url_opener import WebbrowserUrlOpener


def configure_logging(config: AgentConfig) -> None:
    config.log_directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(config.log_directory / "jarvis-agent.log", encoding="utf-8"),
        ],
    )


def build_free_text_action(
    config: AgentConfig, app_catalog: JsonAppCatalog, allowed_actions: list[Action]
) -> FreeTextAction:
    """Fast, cheap model first; the strong model only when the fast one escalates."""
    client = Anthropic(api_key=config.anthropic_api_key)
    action_tools = build_action_tools(app_catalog.app_names())
    fast_planner = ClaudeActionPlanner(
        messages=cast(ClaudeMessages, client.messages),
        model=config.claude_fast_model,
        tools=[*action_tools, ESCALATE_TOOL],
        effort="low",
    )
    strong_planner = ClaudeActionPlanner(
        messages=cast(ClaudeMessages, client.beta.messages),
        model=config.claude_strong_model,
        tools=action_tools,
        effort="medium",
        # If the strong model declines, the API retries on a fallback model in the same call.
        extra_params={"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"},
    )
    return FreeTextAction(
        EscalatingActionPlanner(fast_planner, strong_planner), ActionRegistry(allowed_actions)
    )


def main() -> None:
    """Composition root: the only place that knows every concrete class."""
    load_dotenv()
    config = load_config(os.environ)
    configure_logging(config)

    app_catalog = JsonAppCatalog.from_file(config.apps_file)
    allowed_actions: list[Action] = [
        OpenAppAction(app_catalog, SubprocessAppLauncher()),
        OpenUrlAction(WebbrowserUrlOpener()),
        CreateProjectAction(DirectoryProjectWorkspace(config.projects_root)),
    ]
    # Free-text phrases need Claude, so they are only accepted when a key is configured.
    free_text_actions: list[Action] = []
    if config.anthropic_api_key:
        free_text_actions.append(build_free_text_action(config, app_catalog, allowed_actions))
    action_registry = ActionRegistry([*allowed_actions, *free_text_actions])

    mqtt_client = create_mqtt_client(config)
    process_command = ProcessCommandUseCase(
        command_parser=JsonCommandParser(),
        action_registry=action_registry,
        listeners=[LoggingOutcomeListener(), MqttEventPublisher(mqtt_client, config.events_topic)],
    )
    MqttListener(mqtt_client, config, process_command).run_forever()


if __name__ == "__main__":
    main()
