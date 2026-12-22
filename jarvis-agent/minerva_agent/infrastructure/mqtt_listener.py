import logging
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.properties import Properties
from paho.mqtt.reasoncodes import ReasonCode

from minerva_agent.application.process_command import ProcessCommandUseCase
from minerva_agent.infrastructure.config import AgentConfig

logger = logging.getLogger(__name__)


def create_mqtt_client(config: AgentConfig) -> mqtt.Client:
    client = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="jarvis-agent")
    client.username_pw_set(config.mqtt_username, config.mqtt_password)
    client.tls_set()
    client.reconnect_delay_set(min_delay=1, max_delay=60)
    return client


class MqttListener:
    """Keeps an outbound connection to the broker and hands every message to the use case."""

    def __init__(
        self, client: mqtt.Client, config: AgentConfig, process_command: ProcessCommandUseCase
    ) -> None:
        self._client = client
        self._config = config
        self._process_command = process_command
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def run_forever(self) -> None:
        logger.info("connecting to %s:%s", self._config.mqtt_host, self._config.mqtt_port)
        self._client.connect(self._config.mqtt_host, self._config.mqtt_port)
        self._client.loop_forever(retry_first_connection=True)

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.ConnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        if reason_code.is_failure:
            logger.error("connection refused: %s", reason_code)
            return
        logger.info("connected, listening on %s", self._config.commands_topic)
        client.subscribe(self._config.commands_topic, qos=1)

    def _on_message(self, client: mqtt.Client, userdata: Any, message: mqtt.MQTTMessage) -> None:
        logger.info("received payload: %s", message.payload.decode("utf-8", errors="replace"))
        self._process_command.execute(bytes(message.payload))
