import unittest

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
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


class ActionLogTest(unittest.TestCase):
    def test_logs_each_action_without_secrets(self) -> None:
        registry = ActionRegistry([FixedResultAction("type_text", ActionResult.done("ok"))])

        with self.assertLogs("minerva_agent.actions", "INFO") as logs:
            registry.execute(Command("type_text", target="senha: Segredo123"))

        self.assertIn("type_text", logs.output[0])
        self.assertNotIn("Segredo123", logs.output[0])
