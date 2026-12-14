from __future__ import annotations

import json
import ssl
from collections.abc import Callable
from typing import Any

import paho.mqtt.publish as mqtt_publish

from jarvis_skill.domain.errors import PublishError
from jarvis_skill.domain.pc_command import PcCommand
from jarvis_skill.infrastructure.config import SkillConfig

PublishSingle = Callable[..., Any]


class MqttCommandPublisher:
    """Publishes one command over TLS and disconnects. The skill never subscribes."""

    def __init__(self, config: SkillConfig, publish_single: PublishSingle = mqtt_publish.single):
        self._config = config
        self._publish_single = publish_single

    def publish(self, command: PcCommand) -> None:
        auth: dict[str, str] = {
            "username": self._config.mqtt_username,
            "password": self._config.mqtt_password,
        }
        try:
            self._publish_single(
                self._config.commands_topic,
                payload=json.dumps(command.to_payload()),
                qos=1,
                hostname=self._config.mqtt_host,
                port=self._config.mqtt_port,
                client_id="",
                auth=auth,
                tls={"cert_reqs": ssl.CERT_REQUIRED, "tls_version": ssl.PROTOCOL_TLS_CLIENT},
            )
        except (OSError, ValueError) as error:
            raise PublishError(str(error)) from error
