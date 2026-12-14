import logging

from dotenv import load_dotenv

from jarvis_agent.action_registry import ActionRegistry
from jarvis_agent.actions.open_app import OpenAppAction
from jarvis_agent.command_handler import CommandHandler
from jarvis_agent.config import AgentConfig, load_app_paths, load_config_from_os
from jarvis_agent.mqtt_listener import MqttListener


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


def build_action_registry(config: AgentConfig) -> ActionRegistry:
    action_registry = ActionRegistry()
    action_registry.register("open_app", OpenAppAction(load_app_paths(config.apps_file)))
    return action_registry


def main() -> None:
    load_dotenv()
    config = load_config_from_os()
    configure_logging(config)
    command_handler = CommandHandler(build_action_registry(config))
    MqttListener(config, command_handler).run_forever()


if __name__ == "__main__":
    main()
