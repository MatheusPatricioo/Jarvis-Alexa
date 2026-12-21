"""Free-text phrase -> one allowlisted action, asked to the routed models as a JSON line."""

import json
import re
from collections.abc import Sequence

from jarvis_agent.application.model_router import ModelRouter
from jarvis_agent.domain.action_plan import ActionPlan

TASK = "free_text"
TARGET_ACTIONS = ("open_app", "open_url", "create_project")
JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)

SYSTEM_PROMPT = """You are Jarvis, the voice assistant of one Windows PC. The user speaks
Brazilian Portuguese. Choose what the phrase asks. Reply with ONE line of JSON only:
{"action": "<action>", "target": "<target>"}

Actions:
- open_app: open a program. target is exactly one of: APP_NAMES
- open_url: open a website. target is a full https:// URL
- create_project: create an empty project folder. target uses letters, digits, - and _
- none: nothing above fits. target is ""
- escalate: you are not sure what the phrase means. target is ""

Never invent a program name or a URL the user did not ask for."""


def parse_action_reply(reply: str, app_names: Sequence[str]) -> ActionPlan | None:
    """The plan, or None when the reply is unusable or the model escalated."""
    found = JSON_OBJECT.search(reply)
    if not found:
        return None
    try:
        data = json.loads(found.group())
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    action, target = data.get("action"), data.get("target")
    if action == "none":
        return ActionPlan.no_matching_action()
    if action not in TARGET_ACTIONS or not isinstance(target, str) or not target.strip():
        return None
    if action == "open_app" and target not in app_names:
        return None
    return ActionPlan.run(action, target.strip())


class ModelActionPlanner:
    def __init__(self, router: ModelRouter, app_names: Sequence[str]) -> None:
        self._router = router
        self._app_names = list(app_names)
        self._system = SYSTEM_PROMPT.replace("APP_NAMES", ", ".join(self._app_names) or "(none)")

    def plan(self, text: str) -> ActionPlan:
        plan = self._router.ask(
            TASK, text, self._system, text, lambda reply: parse_action_reply(reply, self._app_names)
        )
        return plan or ActionPlan.no_matching_action()
