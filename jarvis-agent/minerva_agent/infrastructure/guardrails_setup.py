"""Builds the guardrails from guardrails.toml: rules, Llama Guard on Ollama and the block log."""

import http.client
import json
import re
import threading
import time
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from minerva_agent.application.guardrails import Block, GuardedModel, Rule, Verdict
from minerva_agent.application.ports import TextModel
from minerva_agent.domain.errors import PlannerUnavailableError
from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.ollama_model import GPU_RELEASED, KEEP_LOADED, Send, post_json

# Short prompts only: a small window keeps the classifier at about 1 GB of VRAM.
GUARD_CONTEXT_TOKENS = 2048
EXCERPT_CHARS = 200


class LlamaGuard:
    """Llama Guard 3 through Ollama: replies "safe", or "unsafe" and the categories (S1..S14).

    Only the categories in `blocked` stop a phrase, so the owner chooses them in the file.
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        blocked: frozenset[str],
        timeout_s: float = 20.0,
        send: Send = post_json,
    ) -> None:
        self._chat_url = base_url.rstrip("/") + "/api/chat"
        self._generate_url = base_url.rstrip("/") + "/api/generate"
        self.model = model
        self._blocked = blocked
        self._timeout_s = timeout_s
        self._send = send

    def judge(self, request: str, reply: str | None) -> Verdict:
        if GPU_RELEASED.is_set():
            raise PlannerUnavailableError(f"{self.model}: a game has the GPU")
        messages = [{"role": "user", "content": request}]
        if reply is not None:
            messages.append({"role": "assistant", "content": reply})
        body = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "stream": False,
                "keep_alive": KEEP_LOADED,
                "options": {"temperature": 0, "num_ctx": GUARD_CONTEXT_TOKENS},
            }
        ).encode("utf-8")
        try:
            answer = json.loads(self._send(self._chat_url, body, self._timeout_s))["message"][
                "content"
            ]
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as error:
            raise PlannerUnavailableError(f"{self.model}: {error}") from error
        return parse_verdict(str(answer), self._blocked)

    def warm(self) -> None:
        """Loads the classifier now, so the first phrase is not slowed by it. Never raises."""
        try:
            self.judge("oi", None)
        except PlannerUnavailableError:
            pass  # a cold classifier only makes the first phrase slower

    def unload(self) -> None:
        body = json.dumps({"model": self.model, "keep_alive": 0}).encode("utf-8")
        try:
            self._send(self._generate_url, body, self._timeout_s)
        except (OSError, http.client.HTTPException):
            pass  # unloading is a courtesy to the GPU; a stopped Ollama already freed it


def parse_verdict(answer: str, blocked: frozenset[str]) -> Verdict:
    """ "safe" / "unsafe\\nS1,S10" -> Verdict; anything else counts as unsafe (fail closed)."""
    lines = answer.strip().lower().split()
    if lines[:1] == ["safe"]:
        return Verdict(safe=True)
    categories = tuple(sorted(set(re.findall(r"s\d+", answer.lower()))))
    if lines[:1] == ["unsafe"] and categories:
        hit = tuple(category.upper() for category in categories if category.upper() in blocked)
        return Verdict(safe=not hit, categories=hit)
    return Verdict(safe=False, categories=("unreadable",))


class BlockLog:
    """One JSON line per block, with the start of the text: enough to review a filter."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self._path = path
        self._clock = clock
        self._lock = threading.Lock()

    def __call__(self, block: Block) -> None:
        line = json.dumps(
            {
                "time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._clock())),
                "layer": block.layer,
                "direction": block.direction,
                "reason": block.reason,
                "excerpt": block.text[:EXCERPT_CHARS],
            },
            ensure_ascii=False,
        )
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as log:
                log.write(line + "\n")


class GuardrailsConfigError(ConfigError):
    """guardrails.toml is missing a field or has a bad expression."""


def load_rules(data: dict[str, Any]) -> list[Rule]:
    rules: list[Rule] = []
    for raw in data.get("rule", []):
        try:
            checks = frozenset(raw.get("check", ["input", "output"]))
            if not checks <= {"input", "output"}:
                raise GuardrailsConfigError(
                    f"rule {raw['name']}: check must be input and/or output"
                )
            rules.append(
                Rule(
                    name=str(raw["name"]),
                    reply=str(raw["reply"]),
                    patterns=tuple(re.compile(pattern) for pattern in raw["patterns"]),
                    checks=checks,
                )
            )
        except (KeyError, TypeError, re.error) as error:
            raise GuardrailsConfigError(f"guardrails rule {raw!r}: {error}") from error
    return rules


def guard(
    model: TextModel, config_file: Path, ollama_url: str, log_file: Path
) -> tuple[TextModel, LlamaGuard | None]:
    """The model behind the guardrails of `config_file`, and the classifier (to unload it in
    game mode). `enabled = false` in the file is the only way to turn them off."""
    try:
        data = tomllib.loads(config_file.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise GuardrailsConfigError(f"{config_file}: {error}") from error
    if data.get("enabled", True) is False:
        return model, None
    classifier = None
    settings = data.get("llama_guard", {})
    if settings.get("enabled", True):
        classifier = LlamaGuard(
            ollama_url,
            str(settings.get("model", "llama-guard3:1b")),
            frozenset(settings.get("block", [])),
        )
    default_reply = str(settings.get("reply", "Isso eu não vou responder."))
    replies = {str(key): str(value) for key, value in settings.get("replies", {}).items()}

    def classifier_reply(categories: tuple[str, ...]) -> str:
        return next(
            (replies[category] for category in categories if category in replies), default_reply
        )

    guarded = GuardedModel(
        model,
        load_rules(data),
        classifier,
        classifier_reply,
        str(data.get("preamble", "")),
        BlockLog(log_file),
    )
    return guarded, classifier
