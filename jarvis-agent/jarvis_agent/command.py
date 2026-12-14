import json
from dataclasses import dataclass


class InvalidCommandError(ValueError):
    pass


@dataclass(frozen=True)
class Command:
    action: str
    target: str | None
    request_id: str | None


def parse_command(payload: bytes) -> Command:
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
        target=data.get("target"),
        request_id=data.get("request_id"),
    )
