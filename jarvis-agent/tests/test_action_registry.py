import unittest

from jarvis_agent.action_registry import ActionRegistry
from jarvis_agent.action_result import ActionResult
from jarvis_agent.command import Command


class ActionRegistryTest(unittest.TestCase):
    def setUp(self):
        self.action_registry = ActionRegistry()
        self.action_registry.register("say_hello", lambda command: ActionResult.done("hello"))

    def test_executes_registered_action(self):
        result = self.action_registry.execute(Command(action="say_hello", target=None, request_id=None))

        self.assertEqual(ActionResult.done("hello"), result)

    def test_refuses_action_outside_allowlist(self):
        result = self.action_registry.execute(Command(action="delete_files", target=None, request_id=None))

        self.assertEqual(ActionResult.failed("action 'delete_files' is not allowed"), result)
