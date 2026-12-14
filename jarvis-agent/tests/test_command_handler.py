import json
import unittest

from jarvis_agent.action_registry import ActionRegistry
from jarvis_agent.action_result import ActionResult
from jarvis_agent.command_handler import CommandHandler


class CommandHandlerTest(unittest.TestCase):
    def setUp(self):
        action_registry = ActionRegistry()
        action_registry.register("open_app", lambda command: ActionResult.done(f"opened '{command.target}'"))
        self.command_handler = CommandHandler(action_registry)

    def test_returns_done_event_for_allowed_action(self):
        event_payload = self.command_handler.handle(b'{"action": "open_app", "target": "vscode", "request_id": "a1"}')

        self.assertEqual(
            {"request_id": "a1", "action": "open_app", "status": "done", "detail": "opened 'vscode'"},
            json.loads(event_payload),
        )

    def test_returns_failed_event_for_action_outside_allowlist(self):
        event_payload = self.command_handler.handle(b'{"action": "run_shell", "target": "del", "request_id": "a2"}')

        self.assertEqual(
            {"request_id": "a2", "action": "run_shell", "status": "failed", "detail": "action 'run_shell' is not allowed"},
            json.loads(event_payload),
        )

    def test_returns_failed_event_for_invalid_payload(self):
        event_payload = self.command_handler.handle(b"not json")

        self.assertEqual(
            {"request_id": None, "action": None, "status": "failed", "detail": "payload is not valid JSON"},
            json.loads(event_payload),
        )
