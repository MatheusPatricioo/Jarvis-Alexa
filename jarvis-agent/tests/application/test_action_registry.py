import unittest

from jarvis_agent.application.action_registry import ActionRegistry
from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command
from tests.fakes import FixedResultAction


class ActionRegistryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.say_hello = FixedResultAction("say_hello", ActionResult.done("hello"))
        self.action_registry = ActionRegistry([self.say_hello])

    def test_executes_registered_action(self) -> None:
        command = Command(action="say_hello")

        result = self.action_registry.execute(command)

        self.assertEqual(ActionResult.done("hello"), result)
        self.assertEqual([command], self.say_hello.received_commands)

    def test_refuses_action_outside_allowlist(self) -> None:
        result = self.action_registry.execute(Command(action="delete_files"))

        self.assertEqual(ActionResult.failed("action 'delete_files' is not allowed"), result)
        self.assertEqual([], self.say_hello.received_commands)
