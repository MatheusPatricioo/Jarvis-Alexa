import logging

from jarvis_agent.domain.command_outcome import CommandOutcome

logger = logging.getLogger("jarvis_agent.outcomes")


class LoggingOutcomeListener:
    def on_outcome(self, outcome: CommandOutcome) -> None:
        logger.info(
            "request_id=%s action=%s status=%s detail=%s",
            outcome.request_id,
            outcome.action,
            outcome.result.status,
            outcome.result.detail,
        )
