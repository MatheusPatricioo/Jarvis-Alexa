"""Free-text phrase -> one allowlisted action, asked to the routed models as a JSON line.

Each area of Minerva (apps, folders, weather, system...) adds its own PlannerAction: the
prompt lists them, and a reply naming anything else is passed on to the next model.
"""

import json
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from minerva_agent.application.conversation import Conversation, Turn
from minerva_agent.application.model_router import ModelRouter
from minerva_agent.domain.action_plan import MAX_PLAN_STEPS, ActionPlan, PlannedStep
from minerva_agent.domain.app_names import LiveSpokenIndex
from minerva_agent.domain.live_question import is_live_question

TASK = "free_text"
JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def _any_text(target: str) -> bool:
    return bool(target.strip())


@dataclass(frozen=True)
class PlannerAction:
    name: str
    description: str
    """What it does and what `target` must be, for the model."""
    accepts: Callable[[str], bool] = _any_text
    """Checks the model's target before the action ever sees it."""
    needs_target: bool = True
    resolve: Callable[[str], str | None] | None = None
    """Turns the model's target into the exact one ("spotify" -> "Spotify"), or None."""


def app_target(
    app_names: Iterable[str] | Callable[[], Iterable[str]],
) -> Callable[[str], str | None]:
    """The installed app a model named. The list stays out of the prompt: with ~200 apps it
    was half of it, and reading it took seconds on a GPU shared with a game."""
    return LiveSpokenIndex(app_names).find


SYSTEM_PROMPT = """You are Minerva, the voice assistant of one Windows PC. The user speaks
Brazilian Portuguese. Choose what the phrase asks. Reply with ONE line of JSON only:
{"action": "<action>", "target": "<target>"}
When the phrase asks for several things ("abre X e depois Y", "faz X, depois Y"), reply
instead with every step in the order asked, at most MAX_STEPS:
{"steps": [{"action": "<action>", "target": "<target>"}, ...]}

Actions:
ACTIONS
- none: nothing above fits. target is ""
- escalate: you are not sure what the phrase means. target is ""

Never invent a program name, folder or URL the user did not ask for. An installed
program (Spotify, Discord, WhatsApp...) opens as the program, never as its website.
The recent conversation, when given, is context only: use it to understand a follow-up
("e para amanhã?", "abre ele", "explica melhor") and act only on the current phrase.
Whenever you write words the user will hear, you are Minerva, his polite, calm assistant (a woman, so speak of yourself in the feminine): always
address him as "senhor" (never "você" alone, never his name)."""


def default_planner_actions(
    app_names: Iterable[str] | Callable[[], Iterable[str]],
) -> list[PlannerAction]:
    return [
        PlannerAction(
            "open_app",
            "open an installed program. target is its name as the user said it (Spotify, "
            "Chrome, Discord...)",
            resolve=app_target(app_names),
        ),
        PlannerAction(
            "open_url",
            "open a website. target is a full https:// URL",
            lambda target: target.startswith("https://"),
        ),
        PlannerAction(
            "create_project",
            "create an empty project folder. target uses letters, digits, - and _",
        ),
    ]


def _parse_step(data: object, actions: Sequence[PlannerAction]) -> PlannedStep | None:
    if not isinstance(data, dict):
        return None
    name, target = data.get("action"), data.get("target") or ""
    action = next((action for action in actions if action.name == name), None)
    if action is None or not isinstance(target, str):
        return None
    target = target.strip()
    if not action.needs_target:
        return PlannedStep(action.name, target or None)
    if not target or not action.accepts(target):
        return None
    resolved = action.resolve(target) if action.resolve else target
    return PlannedStep(action.name, resolved) if resolved else None


def parse_action_reply(reply: str, actions: Sequence[PlannerAction]) -> ActionPlan | None:
    """The plan, or None when the reply is unusable, the model escalated or found nothing
    ("none"): the router then asks the next model, and only when the last one has nothing
    either does Minerva say he does not know how.

    One action, or {"steps": [...]} for several in order; one unusable step makes the
    whole reply unusable, so a plan never runs half of what was asked.
    """
    found = JSON_OBJECT.search(reply)
    if not found:
        return None
    try:
        data = json.loads(found.group())
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    if data.get("action") == "none":
        # Passed on: a stronger model may know an action, or the answer, the local one did not.
        return None
    raw_steps = data.get("steps", [data])
    if not isinstance(raw_steps, list) or not raw_steps:
        return None
    steps: list[PlannedStep] = []
    for raw_step in raw_steps:
        step = _parse_step(raw_step, actions)
        if step is None:
            return None
        steps.append(step)
    return ActionPlan.run_steps(steps)


class ModelActionPlanner:
    def __init__(
        self,
        router: ModelRouter,
        actions: Sequence[PlannerAction],
        conversation: Conversation | None = None,
        web: Callable[[str], list[str]] | None = None,
    ) -> None:
        """`web` looks a live question up first ("quem ganhou o jogo ontem"), so even the
        local model answers with today's facts."""
        self._router = router
        self._conversation = conversation
        self._web = web
        self._actions = list(actions)
        lines = "\n".join(f"- {action.name}: {action.description}" for action in self._actions)
        self._system = SYSTEM_PROMPT.replace("ACTIONS", lines).replace(
            "MAX_STEPS", str(MAX_PLAN_STEPS)
        )

    @property
    def system_prompt(self) -> str:
        return self._system

    def plan(self, text: str) -> ActionPlan:
        turns = self._conversation.turns() if self._conversation else []
        # A follow-up is as complex as what it follows: after "quem foi Santos Dumont" (Claude),
        # the local model answered "e o que ele inventou?" with an invented fact.
        request = f"{turns[-1].said} {text}" if turns else text
        plan = self._router.ask(
            TASK,
            request,
            self._system,
            self._prompt(text, turns) + self._web_results(text),
            lambda reply: parse_action_reply(reply, self._actions),
        )
        return plan or ActionPlan.no_matching_action()

    def _web_results(self, text: str) -> str:
        if self._web is None or not is_live_question(text):
            return ""
        found = self._web(text)
        if not found:
            return ""
        lines = "\n".join(f"- {snippet}" for snippet in found)
        return f"\n\nResultados da web agora (use só se respondem à frase):\n{lines}"

    @staticmethod
    def _prompt(text: str, turns: list[Turn]) -> str:
        if not turns:
            return text
        lines = "\n".join(f"Dono: {turn.said}\nMinerva: {turn.replied}" for turn in turns)
        return f"Conversa recente:\n{lines}\n\nFrase atual: {text}"
