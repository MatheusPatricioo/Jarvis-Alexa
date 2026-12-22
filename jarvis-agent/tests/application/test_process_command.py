import unittest

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.ports import CommandParser
from minerva_agent.application.process_command import ProcessCommandUseCase
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.command_outcome import CommandOutcome
from tests.fakes import (
    FixedResultAction,
    RecordingOutcomeListener,
    RejectingCommandParser,
    StubCommandParser,
)


class ProcessCommandUseCaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.action_registry = ActionRegistry(
            [FixedResultAction("open_app", ActionResult.done("opened 'vscode'"))]
        )
        self.first_listener = RecordingOutcomeListener()
        self.second_listener = RecordingOutcomeListener()

    def build_use_case(self, command_parser: CommandParser) -> ProcessCommandUseCase:
        return ProcessCommandUseCase(
            command_parser, self.action_registry, [self.first_listener, self.second_listener]
        )

    def test_returns_done_outcome_for_allowed_action(self) -> None:
        use_case = self.build_use_case(
            StubCommandParser(Command(action="open_app", target="vscode", request_id="a1"))
        )

        outcome = use_case.execute(b"any payload")

        self.assertEqual(
            CommandOutcome("a1", "open_app", ActionResult.done("opened 'vscode'")), outcome
        )

    def test_returns_failed_outcome_for_action_outside_allowlist(self) -> None:
        use_case = self.build_use_case(
            StubCommandParser(Command(action="run_shell", request_id="a2"))
        )

        outcome = use_case.execute(b"any payload")

        self.assertEqual(
            CommandOutcome(
                "a2", "run_shell", ActionResult.failed("action 'run_shell' is not allowed")
            ),
            outcome,
        )

    def test_returns_failed_outcome_for_invalid_payload(self) -> None:
        use_case = self.build_use_case(RejectingCommandParser())

        outcome = use_case.execute(b"not json")

        self.assertEqual(
            CommandOutcome(None, None, ActionResult.failed("payload is not valid JSON")), outcome
        )

    def test_notifies_every_listener_with_the_outcome(self) -> None:
        use_case = self.build_use_case(
            StubCommandParser(Command(action="open_app", target="vscode", request_id="a1"))
        )

        outcome = use_case.execute(b"any payload")

        self.assertEqual([outcome], self.first_listener.outcomes)
        self.assertEqual([outcome], self.second_listener.outcomes)

    def test_notifies_listeners_when_payload_is_invalid(self) -> None:
        use_case = self.build_use_case(RejectingCommandParser())

        outcome = use_case.execute(b"not json")

        self.assertEqual([outcome], self.first_listener.outcomes)
