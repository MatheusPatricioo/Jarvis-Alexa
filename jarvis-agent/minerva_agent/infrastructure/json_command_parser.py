import json

from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import InvalidCommandError


def optional_text(data: dict[str, object], field_name: str) -> str | None:
    value = data.get(field_name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise InvalidCommandError(f"field '{field_name}' must be text")
    return value


class JsonCommandParser:
    def parse(self, payload: bytes) -> Command:
        try:
            data = json.loads(payload)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise InvalidCommandError("payload is not valid JSON") from error

        if not isinstance(data, dict):
            raise InvalidCommandError("payload must be a JSON object")

        action = data.get("action")
        if not isinstance(action, str) or not action.strip():
            raise InvalidCommandError("field 'action' is required")

        return Command(
            action=action.strip(),
            target=optional_text(data, "target"),
            request_id=optional_text(data, "request_id"),
            text=optional_text(data, "text"),
        )
