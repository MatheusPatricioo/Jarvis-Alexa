import logging

import paho.mqtt.client as mqtt

from jarvis_agent.command_handler import CommandHandler
from jarvis_agent.config import AgentConfig

logger = logging.getLogger(__name__)


class MqttListener:
    """Keeps an outbound connection to the broker and answers every command."""

    def __init__(self, config: AgentConfig, command_handler: CommandHandler) -> None:
        self._config = config
        self._command_handler = command_handler
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="jarvis-agent")
        self._client.username_pw_set(config.mqtt_username, config.mqtt_password)
        self._client.tls_set()
        self._client.reconnect_delay_set(min_delay=1, max_delay=60)
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def run_forever(self) -> None:
        logger.info("connecting to %s:%s", self._config.mqtt_host, self._config.mqtt_port)
        self._client.connect(self._config.mqtt_host, self._config.mqtt_port)
        self._client.loop_forever(retry_first_connection=True)

    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            logger.error("connection refused: %s", reason_code)
            return
        logger.info("connected, listening on %s", self._config.commands_topic)
        client.subscribe(self._config.commands_topic, qos=1)

    def _on_message(self, client, userdata, message) -> None:
        event_payload = self._command_handler.handle(message.payload)
        client.publish(self._config.events_topic, event_payload, qos=1)
