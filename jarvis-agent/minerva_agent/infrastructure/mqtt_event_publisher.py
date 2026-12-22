from typing import Protocol

from minerva_agent.domain.command_outcome import CommandOutcome
from minerva_agent.infrastructure.json_event_serializer import serialize_outcome


class MessagePublisher(Protocol):
    def publish(self, topic: str, payload: bytes, qos: int) -> object: ...


class MqttEventPublisher:
    """Observer that sends every outcome to the events topic."""

    def __init__(self, message_publisher: MessagePublisher, events_topic: str) -> None:
        self._message_publisher = message_publisher
        self._events_topic = events_topic

    def on_outcome(self, outcome: CommandOutcome) -> None:
        self._message_publisher.publish(self._events_topic, serialize_outcome(outcome), qos=1)
