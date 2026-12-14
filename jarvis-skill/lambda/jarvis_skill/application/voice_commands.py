from __future__ import annotations

from jarvis_skill.application import voice_replies
from jarvis_skill.application.ports import CommandPublisher, RequestIdGenerator
from jarvis_skill.application.routines import Routine
from jarvis_skill.domain.errors import PublishError
from jarvis_skill.domain.pc_command import PcCommand


class VoiceCommands:
    """Turns what was said into a command for the PC and returns what Jarvis answers.

    It answers right away and does not wait for the PC: Alexa gives a skill about 8 seconds.
    """

    def __init__(self, publisher: CommandPublisher, request_ids: RequestIdGenerator) -> None:
        self._publisher = publisher
        self._request_ids = request_ids

    def open_app(self, app_name: str | None) -> str:
        if not app_name or not app_name.strip():
            return voice_replies.WHICH_APP
        command = PcCommand("open_app", self._request_ids.new_id(), target=app_name.strip())
        return self._send(command, "Abrindo no PC.")

    def run_routine(self, routine: Routine) -> str:
        return self._send(
            PcCommand(routine.action, self._request_ids.new_id()), routine.confirmation
        )

    def free_text(self, phrase: str | None) -> str:
        if not phrase or not phrase.strip():
            return voice_replies.WHAT_TO_DO
        command = PcCommand("free_text", self._request_ids.new_id(), text=phrase.strip())
        return self._send(command, "Deixa comigo.")

    def _send(self, command: PcCommand, confirmation: str) -> str:
        try:
            self._publisher.publish(command)
        except PublishError:
            return voice_replies.PC_UNREACHABLE
        return confirmation
