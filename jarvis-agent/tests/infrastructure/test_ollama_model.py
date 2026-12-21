import json
import unittest
import urllib.error

from jarvis_agent.domain.errors import PlannerUnavailableError
from jarvis_agent.infrastructure.ollama_model import OllamaModel


class FakeSend:
    def __init__(self, reply: bytes | Exception) -> None:
        self.reply = reply
        self.calls: list[tuple[str, dict[str, object], float]] = []

    def __call__(self, url: str, body: bytes, timeout_s: float) -> bytes:
        self.calls.append((url, json.loads(body), timeout_s))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def chat_reply(content: str) -> bytes:
    return json.dumps({"message": {"role": "assistant", "content": content}}).encode()


class OllamaModelTest(unittest.TestCase):
    def test_sends_system_and_prompt_without_thinking_and_returns_the_text(self) -> None:
        send = FakeSend(chat_reply("<think>hmm</think>\n click #1 "))
        model = OllamaModel("http://127.0.0.1:11434/", "qwen3:8b", timeout_s=9, send=send)

        reply = model.complete("be brief", "abre")

        self.assertEqual("click #1", reply)
        url, body, timeout_s = send.calls[0]
        self.assertEqual("http://127.0.0.1:11434/api/chat", url)
        self.assertEqual(9, timeout_s)
        self.assertEqual("qwen3:8b", body["model"])
        self.assertFalse(body["stream"])
        self.assertFalse(body["think"])
        self.assertEqual(
            [{"role": "system", "content": "be brief"}, {"role": "user", "content": "abre"}],
            body["messages"],
        )

    def test_server_down_is_unavailable(self) -> None:
        model = OllamaModel("http://x", "m", send=FakeSend(urllib.error.URLError("refused")))

        with self.assertRaises(PlannerUnavailableError):
            model.complete("s", "p")

    def test_garbled_reply_is_unavailable(self) -> None:
        model = OllamaModel("http://x", "m", send=FakeSend(b'{"error": "model not found"}'))

        with self.assertRaises(PlannerUnavailableError):
            model.complete("s", "p")

    def test_refuses_a_non_http_url(self) -> None:
        with self.assertRaises(ValueError):
            OllamaModel("file:///etc/passwd", "m")
