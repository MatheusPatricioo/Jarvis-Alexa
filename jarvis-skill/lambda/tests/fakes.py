from jarvis_skill.domain.errors import PublishError
from jarvis_skill.domain.pc_command import PcCommand


class RecordingPublisher:
    def __init__(self) -> None:
        self.published_commands: list[PcCommand] = []

    def publish(self, command: PcCommand) -> None:
        self.published_commands.append(command)


class UnreachablePublisher:
    def publish(self, command: PcCommand) -> None:
        raise PublishError("broker is down")


class FixedRequestIds:
    def new_id(self) -> str:
        return "req-1"
