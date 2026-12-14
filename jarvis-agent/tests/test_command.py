import unittest

from jarvis_agent.command import Command, InvalidCommandError, parse_command


class ParseCommandTest(unittest.TestCase):
    def test_parses_valid_payload_into_command(self):
        payload = b'{"action": "open_app", "target": "vscode", "request_id": "a1b2c3"}'

        command = parse_command(payload)

        self.assertEqual(Command(action="open_app", target="vscode", request_id="a1b2c3"), command)

    def test_rejects_payload_that_is_not_json(self):
        with self.assertRaises(InvalidCommandError):
            parse_command(b"open vscode")

    def test_rejects_json_that_is_not_an_object(self):
        with self.assertRaises(InvalidCommandError):
            parse_command(b'["open_app"]')

    def test_rejects_payload_without_action(self):
        with self.assertRaises(InvalidCommandError):
            parse_command(b'{"target": "vscode"}')

    def test_rejects_blank_action(self):
        with self.assertRaises(InvalidCommandError):
            parse_command(b'{"action": "   "}')
