import logging

logger = logging.getLogger(__name__)


class LoggingNotifier:
    """For the console version: the notice goes to the log and the console."""

    def notify(self, message: str) -> None:
        logger.info("notice: %s", message)
