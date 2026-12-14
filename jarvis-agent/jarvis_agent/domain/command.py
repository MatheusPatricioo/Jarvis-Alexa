from dataclasses import dataclass


@dataclass(frozen=True)
class Command:
    action: str
    target: str | None = None
    request_id: str | None = None
    text: str | None = None
