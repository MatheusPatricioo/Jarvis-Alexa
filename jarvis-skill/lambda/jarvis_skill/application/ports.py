from __future__ import annotations

from typing import Protocol

from jarvis_skill.domain.pc_command import PcCommand


class CommandPublisher(Protocol):
    def publish(self, command: PcCommand) -> None:
        """Raises PublishError when the broker cannot be reached."""


class RequestIdGenerator(Protocol):
    def new_id(self) -> str: ...
