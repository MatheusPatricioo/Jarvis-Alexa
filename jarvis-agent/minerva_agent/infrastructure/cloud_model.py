"""A free cloud model (Gemini or OpenRouter :free) through their OpenAI-compatible API,
stdlib only. Off until the owner pastes a key in the key window (Chave-nuvem.cmd); the
key stays in a file on drive D and is never logged.

PROVIDERS is copied from Open Ultron's ultron_brain.py (Copyright 2026 Nitish,
Apache-2.0; see third_party/open-ultron). Changed: only the two free providers.
"""

import http.client
import json
import urllib.request
from collections.abc import Callable
from pathlib import Path

from minerva_agent.domain.errors import PlannerUnavailableError
from minerva_agent.domain.live_question import is_personal
from minerva_agent.domain.redaction import redact

PROVIDERS = {  # name: (OpenAI-compatible base URL, key name, default model)
    # Defaults checked 2026-12-16 by Open Ultron; models come and go, so CLOUD_MODEL overrides.
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "GEMINI_API_KEY",
        "gemini-3.8-flash",
    ),
    "openrouter": (
        "https://openrouter.ai/api/v1",
        "OPENROUTER_API_KEY",
        "nvidia/nemotron-3.5-lightning:free",
    ),
}
# A short reply is all the planner needs; it also keeps a free quota lasting.
MAX_TOKENS = 300

PostJson = Callable[[str, bytes, dict[str, str], float], bytes]


def post_json(url: str, body: bytes, headers: dict[str, str], timeout_s: float) -> bytes:
    request = urllib.request.Request(  # noqa: S310 - URLs come from PROVIDERS (https)
        url, data=body, headers={"Content-Type": "application/json", **headers}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=timeout_s) as response:  # noqa: S310
        body_read: bytes = response.read()
        return body_read


class CloudKeys:
    """The keys file on drive D: {"GEMINI_API_KEY": "..."}. Read on every call, so a key
    pasted while Minerva runs works at once."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def get(self, name: str) -> str | None:
        try:
            keys = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        value = keys.get(name) if isinstance(keys, dict) else None
        return value.strip() if isinstance(value, str) and value.strip() else None

    def save(self, name: str, value: str) -> None:
        try:
            keys = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            keys = {}
        keys = keys if isinstance(keys, dict) else {}
        keys[name] = value.strip()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(keys, indent=1), encoding="utf-8")
        temporary.replace(self._path)


class CloudModel:
    name = "cloud"

    def __init__(
        self,
        provider: str,
        keys: CloudKeys,
        model: str | None = None,
        timeout_s: float = 10.0,
        send: PostJson = post_json,
    ) -> None:
        base, self._key_name, default = PROVIDERS[provider]
        self._url = f"{base}/chat/completions"
        self._provider = provider
        self._model = model or default
        self._keys = keys
        self._timeout_s = timeout_s
        self._send = send

    def complete(self, system: str, prompt: str) -> str:
        key = self._keys.get(self._key_name)
        if key is None:
            raise PlannerUnavailableError(f"{self._provider}: no key yet (Chave-nuvem.cmd)")
        if is_personal(prompt):
            # The owner's rule: nothing personal goes to the cloud; the local model answers.
            raise PlannerUnavailableError(f"{self._provider}: personal, stays on this PC")
        body = json.dumps(
            {
                "model": self._model,
                "messages": [
                    {"role": "system", "content": redact(system)},
                    {"role": "user", "content": redact(prompt)},
                ],
                "temperature": 0,
                "max_tokens": MAX_TOKENS,
            }
        ).encode("utf-8")
        headers = {"Authorization": f"Bearer {key}"}
        try:
            raw = self._send(self._url, body, headers, self._timeout_s)
            content = json.loads(raw)["choices"][0]["message"]["content"]
        except (OSError, http.client.HTTPException) as error:
            # The error text never carries the key: it is only in the header.
            raise PlannerUnavailableError(f"{self._provider}: {error}") from error
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise PlannerUnavailableError(f"{self._provider}: bad reply") from error
        if not isinstance(content, str):
            raise PlannerUnavailableError(f"{self._provider}: bad reply")
        return content.strip()
