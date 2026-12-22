"""Complex requests: general questions answered by the AI. Several steps in one phrase are
handled by the free-text planner itself, for every area."""

import re

from minerva_agent.application.actions.answer import AnswerAction
from minerva_agent.areas import ActionArea
from minerva_agent.infrastructure.model_action_planner import PlannerAction

# An answer that only says it does not know is passed to the next model (Claude), never
# spoken: the owner asked to always try Claude before "não sei".
DONT_KNOW = re.compile(
    r"\b(?:nao|não) (?:sei|tenho (?:como|acesso|essa)|consigo)\b|\bdesconhe[cç]o\b"
)


def real_answer(target: str) -> bool:
    return bool(target.strip()) and not DONT_KNOW.search(target.lower())


ANSWER = PlannerAction(
    "answer",
    "answer a question or just talk: math, facts, explanations, advice, opinions, a joke, "
    "small talk, what you can do, current facts such as the weather forecast or news, and "
    "follow-ups on the recent conversation. target is your spoken reply in Brazilian "
    "Portuguese, polite and natural, as Minerva, his assistant, speaking of herself in the feminine and always calling the user \"senhor\": it is spoken, so 1 or 2 short sentences "
    "(at most 40 words, 3 sentences only when asked to explain), no markdown, no lists. Current information needs a web search: if you can search the web, do it; if you "
    "cannot, or you do not know the fact for sure, reply escalate. Never claim you did "
    "something on the PC: a request to do something uses its action, and with no action "
    "for it reply none instead of promising it",
    real_answer,
)


def build_complex_area() -> ActionArea:
    return ActionArea(actions=[AnswerAction()], planner_actions=[ANSWER])
