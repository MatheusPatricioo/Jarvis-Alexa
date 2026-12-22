import json

from minerva_agent.domain.command_outcome import CommandOutcome


def serialize_outcome(outcome: CommandOutcome) -> bytes:
    event = {
        "request_id": outcome.request_id,
        "action": outcome.action,
        "status": outcome.result.status,
        "detail": outcome.result.detail,
    }
    return json.dumps(event).encode("utf-8")
