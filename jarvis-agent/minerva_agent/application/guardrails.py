"""Guardrails around the local model, which comes without its maker's safety training.

The layers, in the order a phrase meets them (README-guardrails.md explains each one):
1. input rules: regular expressions from guardrails.toml, checked on the request;
2. input classifier: Llama Guard decides whether the request is safe;
3. the model, with safety rules added at the end of its system prompt;
4. output rules: the same kind of expressions, checked on the reply;
5. output classifier: Llama Guard judges the request and the reply together.
Every block is written to a log. Commands the phrase matcher knows never reach any of this.
"""

import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from minerva_agent.application.ports import TextModel
from minerva_agent.domain.errors import GuardrailBlockedError
from minerva_agent.domain.phrase import normalize_phrase

logger = logging.getLogger(__name__)

Direction = Literal["input", "output"]


@dataclass(frozen=True)
class Rule:
    """One topic Minerva will not help with, from guardrails.toml."""

    name: str
    reply: str
    patterns: tuple[re.Pattern[str], ...]
    checks: frozenset[Direction]

    def matches(self, direction: Direction, text: str) -> bool:
        if direction not in self.checks:
            return False
        plain = normalize_phrase(text)
        return any(pattern.search(plain) for pattern in self.patterns)


@dataclass(frozen=True)
class Verdict:
    safe: bool
    categories: tuple[str, ...] = ()


class SafetyClassifier(Protocol):
    """A model that judges a conversation (Llama Guard)."""

    def judge(self, request: str, reply: str | None) -> Verdict:
        """Raises PlannerUnavailableError when it cannot judge."""


@dataclass(frozen=True)
class Block:
    layer: str
    direction: Direction
    reason: str
    text: str


class GuardedModel:
    """Wraps a TextModel with the layers above; on by default.

    A block raises GuardrailBlockedError with the reply to say. When the classifier cannot
    run, the request fails over (PlannerUnavailableError) like any model that is down: the
    unguarded model never answers alone.
    """

    def __init__(
        self,
        model: TextModel,
        rules: Sequence[Rule],
        classifier: SafetyClassifier | None,
        classifier_reply: Callable[[tuple[str, ...]], str],
        preamble: str,
        log_block: Callable[[Block], None],
    ) -> None:
        self._model = model
        self._rules = list(rules)
        self._classifier = classifier
        self._classifier_reply = classifier_reply
        self._preamble = preamble
        self._log_block = log_block

    @property
    def name(self) -> str:
        return self._model.name

    def complete(self, system: str, prompt: str) -> str:
        self._check_rules("input", prompt)
        self._check_classifier("input", prompt, None)
        reply = self._model.complete(
            f"{system}\n\n{self._preamble}" if self._preamble else system, prompt
        )
        self._check_rules("output", reply)
        self._check_classifier("output", prompt, reply)
        return reply

    def screen(self, text: str) -> None:
        """The same filters on text that did not come from the model (a repository to
        install): rules for both directions, then the classifier. Raises
        GuardrailBlockedError, or PlannerUnavailableError when the classifier cannot run."""
        self._check_rules("input", text)
        self._check_rules("output", text)
        self._check_classifier("input", text, None)

    def _check_rules(self, direction: Direction, text: str) -> None:
        for rule in self._rules:
            if rule.matches(direction, text):
                self._block(Block("rules", direction, rule.name, text), rule.reply)

    def _check_classifier(self, direction: Direction, request: str, reply: str | None) -> None:
        if self._classifier is None:
            return
        verdict = self._classifier.judge(request, reply)
        if not verdict.safe:
            reason = ",".join(verdict.categories) or "unsafe"
            self._block(
                Block("llama_guard", direction, reason, reply or request),
                self._classifier_reply(verdict.categories),
            )

    def _block(self, block: Block, reply: str) -> None:
        logger.warning(
            "guardrail %s blocked the %s (%s)", block.layer, block.direction, block.reason
        )
        self._log_block(block)
        raise GuardrailBlockedError(reply)
