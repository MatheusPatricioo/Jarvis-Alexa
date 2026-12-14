import logging
import os

from dotenv import load_dotenv

from jarvis_agent.application.action_registry import ActionRegistry
from jarvis_agent.application.actions.open_app import OpenAppAction
from jarvis_agent.application.process_command import ProcessCommandUseCase
from jarvis_agent.infrastructure.config import AgentConfig, load_config
from jarvis_agent.infrastructure.json_app_catalog import JsonAppCatalog
from jarvis_agent.infrastructure.json_command_parser import JsonCommandParser
from jarvis_agent.infrastructure.logging_outcome_listener import LoggingOutcomeListener
from jarvis_agent.infrastructure.mqtt_event_publisher import MqttEventPublisher
from jarvis_agent.infrastructure.mqtt_listener import MqttListener, create_mqtt_client
from jarvis_agent.infrastructure.subprocess_app_launcher import SubprocessAppLauncher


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


def main() -> None:
    """Composition root: the only place that knows every concrete class."""
    load_dotenv()
    config = load_config(os.environ)
    configure_logging(config)

    action_registry = ActionRegistry(
        [
            OpenAppAction(JsonAppCatalog.from_file(config.apps_file), SubprocessAppLauncher()),
        ]
    )

    mqtt_client = create_mqtt_client(config)
    process_command = ProcessCommandUseCase(
        command_parser=JsonCommandParser(),
        action_registry=action_registry,
        listeners=[LoggingOutcomeListener(), MqttEventPublisher(mqtt_client, config.events_topic)],
    )
    MqttListener(mqtt_client, config, process_command).run_forever()


if __name__ == "__main__":
    main()
