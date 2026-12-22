import json
import unittest

from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command_outcome import CommandOutcome
from minerva_agent.infrastructure.mqtt_event_publisher import MqttEventPublisher


class RecordingMessagePublisher:
    def __init__(self) -> None:
        self.messages: list[tuple[str, object, int]] = []

    def publish(self, topic: str, payload: bytes, qos: int) -> None:
        self.messages.append((topic, json.loads(payload), qos))


class MqttEventPublisherTest(unittest.TestCase):
    def setUp(self) -> None:
        self.message_publisher = RecordingMessagePublisher()
        self.event_publisher = MqttEventPublisher(self.message_publisher, "jarvis/pc/events")

    def test_publishes_outcome_as_json_on_events_topic(self) -> None:
        self.event_publisher.on_outcome(
            CommandOutcome("a1", "open_app", ActionResult.done("opened 'vscode'"))
        )

        expected_event = {
            "request_id": "a1",
            "action": "open_app",
            "status": "done",
            "detail": "opened 'vscode'",
        }
        self.assertEqual([("jarvis/pc/events", expected_event, 1)], self.message_publisher.messages)
