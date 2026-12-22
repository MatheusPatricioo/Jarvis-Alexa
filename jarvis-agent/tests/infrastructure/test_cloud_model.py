import json
import tempfile
import unittest
from pathlib import Path

from minerva_agent.domain.errors import PlannerUnavailableError
from minerva_agent.infrastructure.cloud_model import CloudKeys, CloudModel

REPLY = json.dumps({"choices": [{"message": {"content": ' {"action": "answer"} '}}]}).encode()


class Sent:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object], dict[str, str]]] = []

    def __call__(self, url: str, body: bytes, headers: dict[str, str], timeout_s: float) -> bytes:
        self.calls.append((url, json.loads(body), headers))
        return REPLY


class CloudModelTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.keys = CloudKeys(Path(folder.name) / "cloud-keys.json")
        self.sent = Sent()

    def model(self) -> CloudModel:
        return CloudModel("gemini", self.keys, send=self.sent)

    def test_without_a_key_it_is_skipped(self) -> None:
        with self.assertRaises(PlannerUnavailableError):
            self.model().complete("sistema", "quem descobriu o Brasil?")
        self.assertEqual([], self.sent.calls)

    def test_sends_the_key_only_in_the_header_and_hides_secrets(self) -> None:
        self.keys.save("GEMINI_API_KEY", " chave-teste ")

        reply = self.model().complete("sistema", "o token ghp_" + "a" * 36 + " é de quem?")

        url, body, headers = self.sent.calls[0]
        self.assertEqual('{"action": "answer"}', reply)
        self.assertTrue(url.startswith("https://generativelanguage.googleapis.com/"))
        self.assertEqual("Bearer chave-teste", headers["Authorization"])
        self.assertNotIn("chave-teste", json.dumps(body))
        self.assertNotIn("ghp_" + "a" * 36, json.dumps(body))

    def test_personal_text_never_leaves_the_pc(self) -> None:
        self.keys.save("GEMINI_API_KEY", "chave-teste")

        with self.assertRaises(PlannerUnavailableError):
            self.model().complete("sistema", "qual é a minha senha do wifi?")
        self.assertEqual([], self.sent.calls)


if __name__ == "__main__":
    unittest.main()
