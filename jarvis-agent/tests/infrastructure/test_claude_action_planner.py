import unittest
from dataclasses import dataclass, field
from typing import Any

import httpx2
from anthropic import APIConnectionError

from jarvis_agent.domain.action_plan import ActionPlan
from jarvis_agent.domain.errors import PlannerUnavailableError
from jarvis_agent.infrastructure.claude_action_planner import ClaudeActionPlanner
from jarvis_agent.infrastructure.claude_tools import ESCALATE_TOOL_NAME


@dataclass
class FakeTextBlock:
    text: str
    type: str = "text"


@dataclass
class FakeToolUseBlock:
    name: str
    input: dict[str, Any]
    type: str = "tool_use"


@dataclass
class FakeResponse:
    content: list[Any]
    stop_reason: str | None = "end_turn"


@dataclass
class FakeClaudeMessages:
    response: FakeResponse
    received_params: list[dict[str, Any]] = field(default_factory=list)

    def create(self, **params: Any) -> FakeResponse:
        self.received_params.append(params)
        return self.response


def build_planner(messages: FakeClaudeMessages) -> ClaudeActionPlanner:
    return ClaudeActionPlanner(
        messages=messages,
        model="claude-haiku-5-5",
        tools=[{"name": "open_url"}],
        effort="low",
        extra_params={"metadata": {"user_id": "jarvis"}},
    )


class DownClaudeMessages:
    def create(self, **params: Any) -> FakeResponse:
        raise APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com"))


class ClaudeActionPlannerTest(unittest.TestCase):
    def test_raises_planner_unavailable_when_api_is_down(self) -> None:
        planner = ClaudeActionPlanner(
            messages=DownClaudeMessages(), model="claude-haiku-5-5", tools=[], effort="low"
        )

        with self.assertRaises(PlannerUnavailableError):
            planner.plan("abre o YouTube")

    def test_turns_tool_use_into_action_plan(self) -> None:
        messages = FakeClaudeMessages(
            FakeResponse([FakeToolUseBlock("open_url", {"target": "https://www.youtube.com"})])
        )

        plan = build_planner(messages).plan("abre o YouTube")

        self.assertEqual(ActionPlan.run("open_url", "https://www.youtube.com"), plan)

    def test_sends_phrase_to_configured_model_with_tools(self) -> None:
        messages = FakeClaudeMessages(FakeResponse([FakeTextBlock("ok")]))

        build_planner(messages).plan("abre o YouTube")

        sent = messages.received_params[0]
        self.assertEqual("claude-haiku-5-5", sent["model"])
        self.assertEqual([{"name": "open_url"}], sent["tools"])
        self.assertEqual({"effort": "low"}, sent["output_config"])
        self.assertEqual({"user_id": "jarvis"}, sent["metadata"])
        self.assertEqual([{"role": "user", "content": "abre o YouTube"}], sent["messages"])

    def test_returns_no_matching_action_when_model_answers_with_text(self) -> None:
        messages = FakeClaudeMessages(FakeResponse([FakeTextBlock("Não consigo fazer café.")]))

        plan = build_planner(messages).plan("faz um café")

        self.assertEqual(ActionPlan.no_matching_action(), plan)

    def test_returns_needs_stronger_model_when_model_escalates(self) -> None:
        messages = FakeClaudeMessages(FakeResponse([FakeToolUseBlock(ESCALATE_TOOL_NAME, {})]))

        plan = build_planner(messages).plan("põe aquele vídeo de ontem")

        self.assertEqual(ActionPlan.needs_stronger_model(), plan)

    def test_returns_no_matching_action_when_model_refuses(self) -> None:
        messages = FakeClaudeMessages(
            FakeResponse([FakeToolUseBlock("open_url", {"target": "https://x.com"})], "refusal")
        )

        plan = build_planner(messages).plan("frase recusada")

        self.assertEqual(ActionPlan.no_matching_action(), plan)

    def test_keeps_target_empty_when_model_sends_no_text_target(self) -> None:
        messages = FakeClaudeMessages(FakeResponse([FakeToolUseBlock("open_url", {"target": 42})]))

        plan = build_planner(messages).plan("abre o site")

        self.assertEqual(ActionPlan.run("open_url", None), plan)
