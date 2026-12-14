from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PcCommand:
    """What travels to the PC through the broker."""

    action: str
    request_id: str
    target: str | None = None
    text: str | None = None

    def to_payload(self) -> dict[str, str]:
        payload = {"action": self.action, "request_id": self.request_id}
        if self.target is not None:
            payload["target"] = self.target
        if self.text is not None:
            payload["text"] = self.text
        return payload
