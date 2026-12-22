from collections.abc import Callable

from minerva_agent.domain.action_result import STATUS_DONE
from minerva_agent.domain.command_outcome import CommandOutcome

DONE_WORD = "Pronto, senhor."


class SpokenDoneListener:
    """An action that worked with nothing to tell (an app or a site opened) still gets a
    spoken "Pronto.", so the owner knows he was obeyed. Answers and failures are already
    spoken by the notifier; the tray stays quiet for these."""

    def __init__(self, say: Callable[[str], None]) -> None:
        self._say = say

    def on_outcome(self, outcome: CommandOutcome) -> None:
        if outcome.result.status == STATUS_DONE and not outcome.result.shown:
            self._say(DONE_WORD)
