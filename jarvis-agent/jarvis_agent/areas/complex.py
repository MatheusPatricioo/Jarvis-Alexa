"""Complex requests: general questions answered by the AI. Several steps in one phrase are
handled by the free-text planner itself, for every area."""

from jarvis_agent.application.actions.answer import AnswerAction
from jarvis_agent.areas import ActionArea
from jarvis_agent.infrastructure.model_action_planner import PlannerAction

ANSWER = PlannerAction(
    "answer",
    "answer a general question (math, facts, what something is). target is the answer "
    "itself in Brazilian Portuguese, to be spoken: at most 2 short sentences, no markdown, "
    "no lists. If you do not know the fact for sure, say you do not know. Only for "
    "questions: never for a request to do something (reminders, timers, messages, "
    "settings); with no action for it, reply none instead of promising it",
)


def build_complex_area() -> ActionArea:
    return ActionArea(actions=[AnswerAction()], planner_actions=[ANSWER])
