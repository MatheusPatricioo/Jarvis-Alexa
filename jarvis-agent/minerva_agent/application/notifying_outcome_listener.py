from minerva_agent.application.ports import Notifier
from minerva_agent.domain.action_result import STATUS_FAILED
from minerva_agent.domain.command_outcome import CommandOutcome

NOT_DONE_PREFIX = "Não consegui"


class NotifyingOutcomeListener:
    """Minerva never stays silent: every failure and every answer reaches the owner."""

    def __init__(self, notifier: Notifier) -> None:
        self._notifier = notifier

    def on_outcome(self, outcome: CommandOutcome) -> None:
        result = outcome.result
        if result.status == STATUS_FAILED:
            self._notifier.notify(f"{NOT_DONE_PREFIX}: {result.detail}")
        elif result.shown:
            self._notifier.notify(result.detail)
