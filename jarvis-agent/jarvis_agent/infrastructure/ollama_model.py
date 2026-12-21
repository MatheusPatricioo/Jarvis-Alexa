"""The local model on the GPU, through the Ollama HTTP API (stdlib only)."""

import http.client
import json
import re
import urllib.request
from collections.abc import Callable

from jarvis_agent.domain.errors import PlannerUnavailableError

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)

Send = Callable[[str, bytes, float], bytes]


def post_json(url: str, body: bytes, timeout_s: float) -> bytes:
    request = urllib.request.Request(  # noqa: S310 - OllamaModel only accepts http(s) URLs
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=timeout_s) as response:  # noqa: S310
        body_read: bytes = response.read()
        return body_read


class OllamaModel:
    name = "local"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_s: float = 120.0,
        context_tokens: int = 8192,
        send: Send = post_json,
    ) -> None:
        if not base_url.startswith(("http://", "https://")):
            raise ValueError(f"Ollama URL must start with http:// or https://: {base_url!r}")
        self._chat_url = base_url.rstrip("/") + "/api/chat"
        self._model = model
        self._timeout_s = timeout_s
        self._context_tokens = context_tokens
        self._send = send

    def complete(self, system: str, prompt: str) -> str:
        body = json.dumps(
            {
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "think": False,
                "options": {"temperature": 0, "num_ctx": self._context_tokens},
            }
        ).encode("utf-8")
        try:
            raw = self._send(self._chat_url, body, self._timeout_s)
            content = json.loads(raw)["message"]["content"]
        except (OSError, http.client.HTTPException) as error:
            raise PlannerUnavailableError(f"ollama {self._model}: {error}") from error
        except (ValueError, KeyError, TypeError) as error:
            raise PlannerUnavailableError(f"ollama {self._model}: bad reply") from error
        if not isinstance(content, str):
            raise PlannerUnavailableError(f"ollama {self._model}: bad reply")
        return THINK_BLOCK.sub("", content).strip()
