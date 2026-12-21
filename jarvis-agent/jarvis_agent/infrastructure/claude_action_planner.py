from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from anthropic import APIError

from jarvis_agent.domain.action_plan import ActionPlan
from jarvis_agent.domain.errors import PlannerUnavailableError
from jarvis_agent.infrastructure.claude_tools import ESCALATE_TOOL_NAME, ToolDefinition

SYSTEM_PROMPT = (
    "You are Jarvis, the voice assistant of one Windows PC. The user speaks Brazilian "
    "Portuguese. Pick at most one tool that does what the phrase asks. If no tool fits, "
    "answer in one short sentence and call no tool. Never invent a program name or a URL "
    "the user did not ask for."
)


class ContentBlock(Protocol):
    @property
    def type(self) -> str: ...


class ClaudeResponse(Protocol):
    @property
    def stop_reason(self) -> str | None: ...

    @property
    def content(self) -> Sequence[ContentBlock]: ...


class ClaudeMessages(Protocol):
    """The slice of the Anthropic SDK this adapter uses (client.messages or client.beta.messages)."""

    def create(self, **params: Any) -> ClaudeResponse: ...


class ClaudeActionPlanner:
    """Asks one Claude model which allowlisted tool matches a phrase."""

    def __init__(
        self,
        messages: ClaudeMessages,
        model: str,
        tools: Sequence[ToolDefinition],
        effort: str,
        extra_params: Mapping[str, Any] | None = None,
    ) -> None:
        self._messages = messages
        self._model = model
        self._tools = list(tools)
        self._effort = effort
        self._extra_params = dict(extra_params or {})

    def plan(self, text: str) -> ActionPlan:
        try:
            response = self._messages.create(
                model=self._model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=self._tools,
                tool_choice={"type": "auto", "disable_parallel_tool_use": True},
                output_config={"effort": self._effort},
                messages=[{"role": "user", "content": text}],
                **self._extra_params,
            )
        except APIError as error:
            # Outage, timeout, network or quota: the agent must keep running.
            raise PlannerUnavailableError(f"{self._model}: {error}") from error
        if response.stop_reason == "refusal":
            return ActionPlan.no_matching_action()

        tool_uses = [block for block in response.content if block.type == "tool_use"]
        if not tool_uses:
            return ActionPlan.no_matching_action()
        return self._to_plan(tool_uses[0])

    def _to_plan(self, tool_use: ContentBlock) -> ActionPlan:
        tool_name = getattr(tool_use, "name", None)
        tool_input = getattr(tool_use, "input", None)
        if not isinstance(tool_name, str):
            return ActionPlan.no_matching_action()
        if tool_name == ESCALATE_TOOL_NAME:
            return ActionPlan.needs_stronger_model()

        target = tool_input.get("target") if isinstance(tool_input, dict) else None
        return ActionPlan.run(tool_name, target if isinstance(target, str) else None)
