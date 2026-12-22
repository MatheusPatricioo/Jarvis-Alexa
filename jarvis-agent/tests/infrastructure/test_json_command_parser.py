import unittest

from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import InvalidCommandError
from minerva_agent.infrastructure.json_command_parser import JsonCommandParser


class JsonCommandParserTest(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = JsonCommandParser()

    def test_parses_valid_payload_into_command(self) -> None:
        command = self.parser.parse(
            b'{"action": "open_app", "target": "vscode", "request_id": "a1b2c3"}'
        )

        self.assertEqual(Command(action="open_app", target="vscode", request_id="a1b2c3"), command)

    def test_reads_text_of_free_text_command(self) -> None:
        command = self.parser.parse(b'{"action": "free_text", "text": "abre o YouTube"}')

        self.assertEqual(Command(action="free_text", text="abre o YouTube"), command)

    def test_rejects_text_that_is_not_a_string(self) -> None:
        with self.assertRaises(InvalidCommandError):
            self.parser.parse(b'{"action": "free_text", "text": 42}')

    def test_rejects_payload_that_is_not_json(self) -> None:
        with self.assertRaises(InvalidCommandError):
            self.parser.parse(b"open vscode")

    def test_rejects_json_that_is_not_an_object(self) -> None:
        with self.assertRaises(InvalidCommandError):
            self.parser.parse(b'["open_app"]')

    def test_rejects_payload_without_action(self) -> None:
        with self.assertRaises(InvalidCommandError):
            self.parser.parse(b'{"target": "vscode"}')

    def test_rejects_blank_action(self) -> None:
        with self.assertRaises(InvalidCommandError):
            self.parser.parse(b'{"action": "   "}')
