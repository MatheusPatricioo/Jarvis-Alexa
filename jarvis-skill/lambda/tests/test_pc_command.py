import unittest

from jarvis_skill.domain.pc_command import PcCommand


class PcCommandTest(unittest.TestCase):
    def test_payload_has_only_action_and_request_id_for_a_routine(self) -> None:
        command = PcCommand("lock_computer", "req-1")

        self.assertEqual({"action": "lock_computer", "request_id": "req-1"}, command.to_payload())

    def test_payload_carries_the_target(self) -> None:
        command = PcCommand("open_app", "req-1", target="vscode")

        self.assertEqual("vscode", command.to_payload()["target"])

    def test_payload_carries_the_free_text(self) -> None:
        command = PcCommand("free_text", "req-1", text="abre o youtube")

        self.assertEqual("abre o youtube", command.to_payload()["text"])
