"""Complex requests: general questions answered by the AI. Several steps in one phrase are
handled by the free-text planner itself, for every area."""

import re

from jarvis_agent.application.actions.answer import AnswerAction
from jarvis_agent.areas import ActionArea
from jarvis_agent.infrastructure.model_action_planner import PlannerAction

# An answer that only says it does not know is passed to the next model (Claude), never
# spoken: the owner asked to always try Claude before "não sei".
DONT_KNOW = re.compile(
    r"\b(?:nao|não) (?:sei|tenho (?:como|acesso|essa)|consigo)\b|\bdesconhe[cç]o\b"
)


def real_answer(target: str) -> bool:
    return bool(target.strip()) and not DONT_KNOW.search(target.lower())


ANSWER = PlannerAction(
    "answer",
    "answer a general question (math, facts, what something is, and current facts such as "
    "the weather forecast or news). target is the answer itself in Brazilian Portuguese, to "
    "be spoken: at most 2 short sentences, no markdown, no lists. Current information needs "
    "a web search: if you can search the web, do it; if you cannot, or you do not know the "
    "fact for sure, reply escalate. Only for questions: never for a request to do something "
    "(reminders, timers, messages, settings); with no action for it, reply none instead of "
    "promising it",
    real_answer,
)


def build_complex_area() -> ActionArea:
    return ActionArea(actions=[AnswerAction()], planner_actions=[ANSWER])
