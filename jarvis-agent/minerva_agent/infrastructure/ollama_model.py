"""The local model on the GPU, through the Ollama HTTP API (stdlib only)."""

import http.client
import json
import logging
import re
import threading
import time
import urllib.request
from collections.abc import Callable

from minerva_agent.domain.errors import PlannerUnavailableError

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)
# Ollama unloads an idle model after 5 minutes and the next request waited 30-77 s for it.
KEEP_LOADED = -1
# One GPU per PC: while a game runs every local model lets it go (the game watcher sets it).
GPU_RELEASED = threading.Event()

logger = logging.getLogger(__name__)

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
        self._generate_url = base_url.rstrip("/") + "/api/generate"
        self._model = model
        self._timeout_s = timeout_s
        self._context_tokens = context_tokens
        self._send = send

    def complete(self, system: str, prompt: str) -> str:
        if GPU_RELEASED.is_set():
            raise PlannerUnavailableError(f"ollama {self._model}: a game has the GPU")
        return self._chat(system, prompt, {})

    def warm(self, system: str) -> None:
        """Loads the model and caches this system prompt, so the first phrase is fast.
        Never raises: a cold model only makes the first answer slow."""
        started = time.monotonic()
        try:
            self._chat(system, "oi", {"num_predict": 1})
        except PlannerUnavailableError:
            logger.warning("could not warm %s", self._model, exc_info=True)
            return
        logger.info("warmed %s in %.1f s", self._model, time.monotonic() - started)

    def unload(self) -> None:
        """Frees the GPU now. Never raises."""
        body = json.dumps({"model": self._model, "keep_alive": 0}).encode("utf-8")
        try:
            self._send(self._generate_url, body, self._timeout_s)
        except (OSError, http.client.HTTPException):
            logger.warning("could not unload %s", self._model, exc_info=True)

    def _chat(self, system: str, prompt: str, options: dict[str, int]) -> str:
        body = json.dumps(
            {
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "think": False,
                "keep_alive": KEEP_LOADED,
                # num_ctx never changes: a different value makes Ollama reload the model.
                "options": {"temperature": 0, "num_ctx": self._context_tokens, **options},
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
