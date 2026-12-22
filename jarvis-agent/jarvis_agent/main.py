import os

from dotenv import load_dotenv

from jarvis_agent.application.process_command import ProcessCommandUseCase
from jarvis_agent.areas import build_areas
from jarvis_agent.composition import build_action_registry, configure_logging, start_local_model
from jarvis_agent.infrastructure.config import load_config
from jarvis_agent.infrastructure.json_command_parser import JsonCommandParser
from jarvis_agent.infrastructure.logging_outcome_listener import LoggingOutcomeListener
from jarvis_agent.infrastructure.mqtt_event_publisher import MqttEventPublisher
from jarvis_agent.infrastructure.mqtt_listener import MqttListener, create_mqtt_client


def main() -> None:
    """Composition root of the MQTT channel (Alexa and other remote commands)."""
    load_dotenv()
    config = load_config(os.environ)
    configure_logging(config.log_directory, "jarvis-agent.log")
    start_local_model(config.ai)

    action_registry, _, _, _ = build_action_registry(config, areas=build_areas(os.environ))
    mqtt_client = create_mqtt_client(config)
    process_command = ProcessCommandUseCase(
        command_parser=JsonCommandParser(),
        action_registry=action_registry,
        listeners=[LoggingOutcomeListener(), MqttEventPublisher(mqtt_client, config.events_topic)],
    )
    MqttListener(mqtt_client, config, process_command).run_forever()


if __name__ == "__main__":
    main()
