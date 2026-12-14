import unittest

from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command_outcome import CommandOutcome
from jarvis_agent.infrastructure.logging_outcome_listener import LoggingOutcomeListener


class LoggingOutcomeListenerTest(unittest.TestCase):
    def test_logs_status_and_detail_of_outcome(self) -> None:
        with self.assertLogs("jarvis_agent.outcomes", level="INFO") as captured_logs:
            LoggingOutcomeListener().on_outcome(
                CommandOutcome("a1", "open_app", ActionResult.failed("not allowed"))
            )

        self.assertIn("status=failed detail=not allowed", captured_logs.output[0])
