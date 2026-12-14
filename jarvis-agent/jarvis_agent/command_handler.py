import json
import logging

from jarvis_agent.action_registry import ActionRegistry
from jarvis_agent.action_result import ActionResult
from jarvis_agent.command import InvalidCommandError, parse_command

logger = logging.getLogger(__name__)


class CommandHandler:
    """Turns a raw MQTT payload into an event payload for the events topic."""

    def __init__(self, action_registry: ActionRegistry) -> None:
        self._action_registry = action_registry

    def handle(self, payload: bytes) -> bytes:
        logger.info("received payload: %s", payload.decode("utf-8", errors="replace"))

        try:
            command = parse_command(payload)
        except InvalidCommandError as error:
            logger.warning("rejected payload: %s", error)
            return self._build_event(None, None, ActionResult.failed(str(error)))

        result = self._action_registry.execute(command)
        logger.info("action=%s target=%s status=%s detail=%s",
                    command.action, command.target, result.status, result.detail)
        return self._build_event(command.request_id, command.action, result)

    @staticmethod
    def _build_event(request_id: str | None, action: str | None, result: ActionResult) -> bytes:
        event = {
            "request_id": request_id,
            "action": action,
            "status": result.status,
            "detail": result.detail,
        }
        return json.dumps(event).encode("utf-8")
