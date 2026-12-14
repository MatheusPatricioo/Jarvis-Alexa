import json
import unittest
from typing import Any

from jarvis_skill.domain.errors import PublishError
from jarvis_skill.domain.pc_command import PcCommand
from jarvis_skill.infrastructure.config import load_config
from jarvis_skill.infrastructure.mqtt_command_publisher import MqttCommandPublisher

CONFIG = load_config(
    {"MQTT_HOST": "broker.example", "MQTT_USERNAME": "jarvis-skill", "MQTT_PASSWORD": "secret"}
)


class RecordingPublishSingle:
    def __init__(self) -> None:
        self.topic = ""
        self.options: dict[str, Any] = {}

    def __call__(self, topic: str, **options: Any) -> None:
        self.topic = topic
        self.options = options


def refuse_connection(topic: str, **options: Any) -> None:
    raise ConnectionRefusedError("refused")


class MqttCommandPublisherTest(unittest.TestCase):
    def setUp(self) -> None:
        self.publish_single = RecordingPublishSingle()
        self.publisher = MqttCommandPublisher(CONFIG, self.publish_single)

    def test_publishes_to_the_commands_topic(self) -> None:
        self.publisher.publish(PcCommand("lock_computer", "req-1"))

        self.assertEqual("jarvis/pc/commands", self.publish_single.topic)

    def test_publishes_the_command_as_json(self) -> None:
        self.publisher.publish(PcCommand("lock_computer", "req-1"))

        payload = json.loads(self.publish_single.options["payload"])
        self.assertEqual({"action": "lock_computer", "request_id": "req-1"}, payload)

    def test_always_uses_tls(self) -> None:
        self.publisher.publish(PcCommand("lock_computer", "req-1"))

        self.assertIn("cert_reqs", self.publish_single.options["tls"])

    def test_authenticates_with_the_skill_user(self) -> None:
        self.publisher.publish(PcCommand("lock_computer", "req-1"))

        self.assertEqual("jarvis-skill", self.publish_single.options["auth"]["username"])

    def test_connection_failure_becomes_a_publish_error(self) -> None:
        publisher = MqttCommandPublisher(CONFIG, refuse_connection)

        with self.assertRaises(PublishError):
            publisher.publish(PcCommand("lock_computer", "req-1"))
